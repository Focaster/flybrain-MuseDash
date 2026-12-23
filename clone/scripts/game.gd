extends Node2D
## semu shad - a Muse Dash style two-lane rhythm game.
##
## Everything is drawn in code so the project has no art dependencies yet; the
## gameplay layer (judging, scoring, note lifecycle, anti-peek source) is the part
## that matters and it is shared with the brain bridge.
##
## Command line (after `--`):
##   --bot              autoplay with the rule bot instead of the keyboard
##   --chart=<res path> pick a chart
##   --headless-run     print a JSON summary and quit when the song ends
##   --replay=<path>    record every input to a JSON file

const ChartScript = preload("res://scripts/song_chart.gd")
const JudgeScript = preload("res://scripts/judge.gd")
const StateScript = preload("res://scripts/play_state.gd")
const SourceScript = preload("res://scripts/note_source.gd")
const LinkScript = preload("res://scripts/brain_link.gd")

const LANE_GROUND := 0
const LANE_AIR := 1

const KEY_AIR := KEY_D      # 上方轨道
const KEY_GROUND := KEY_K   # 下方轨道

const JUDGE_X := 300.0
const LANE_Y := [560.0, 380.0]
const LANE_H := 130.0
const NOTE_R := 26.0

const BOT_WINDOW_MS := 9.0
const FX_LIFE_MS := 330.0

const COL_BG := Color("#0d1117")
const COL_GROUND := Color("#1b2430")
const COL_AIR := Color("#141d2b")
const COL_LINE := Color("#7dd3fc")
const COL_TAP := Color("#f2c14e")
const COL_HOLD := Color("#67e8f9")
const COL_GEAR := Color("#c084fc")
const COL_TRAP := Color("#ef4444")
const COL_TEXT := Color("#e6edf3")
const COL_DIM := Color("#8b98a5")

var chart_path := "res://charts/tutorial_easy.json"
var use_bot := false
var use_brain := false
var brain_port := 8765
var brain_link = null   # BrainLink, kept untyped so a fresh script registers cleanly
var headless_run := false
var replay_path := ""

var chart: SongChart
var judge: Judge
var state: PlayState
var source: NoteSource

var audio_player: AudioStreamPlayer
var audio_ready := false
var audio_offset_ms := 0.0
var offset_from_cli := false

var now_ms := 0.0
var running := true
var finished := false
var scroll_ms := 1300.0

var held := {0: false, 1: false}
var pending: Array = []   # timestamped actions waiting for their moment
var brain_feedback: Array = []   # judgements since the last state message
var airborne := false
var char_y := LANE_Y[1]
var recorded: Array = []
var popups: Array = []
var fx: Array = []
var hit_flash := 0.0
var bot_holding := {0: null, 1: null}
var notes_hit_by_bot := 0


func _ready() -> void:
	_parse_args()
	chart = ChartScript.load_file(chart_path)
	if chart == null:
		push_error("cannot load chart: " + chart_path)
		get_tree().quit(2)
		return
	scroll_ms = chart.scroll_ms
	judge = JudgeScript.new(chart)
	state = StateScript.new()
	source = SourceScript.new(chart, scroll_ms)
	print("chart: %s  notes=%d  bpm=%.0f" % [chart.title, chart.notes.size(), chart.bpm])
	print("display server: %s  font=%s" % [DisplayServer.get_name(), str(ThemeDB.fallback_font != null)])
	_setup_audio()
	if use_brain:
		brain_link = LinkScript.new()
		if not brain_link.listen(brain_port):
			use_brain = false


## Audio is the master clock when a song is present; the fixed step clock is only
## used when running headless (no output device) or when the chart has no audio.
func _setup_audio() -> void:
	if chart.audio == "" or DisplayServer.get_name() == "headless":
		return
	var stream = load(chart.audio)
	if stream == null:
		push_warning("audio not found: " + chart.audio)
		return
	audio_player = AudioStreamPlayer.new()
	audio_player.stream = stream
	audio_player.volume_db = -6.0
	add_child(audio_player)
	audio_player.play()
	audio_ready = true
	if not offset_from_cli:
		audio_offset_ms = chart.offset_ms
	print("audio: %s  started (offset %.0f ms)" % [chart.audio, audio_offset_ms])


func _song_time_ms() -> float:
	if not audio_ready or audio_player == null or not audio_player.playing:
		return now_ms
	var t: float = audio_player.get_playback_position()
	t += AudioServer.get_time_since_last_mix()
	t -= AudioServer.get_output_latency()
	return t * 1000.0 - audio_offset_ms


func _parse_args() -> void:
	# args after `--` land in get_cmdline_user_args(), not get_cmdline_args()
	for a in OS.get_cmdline_user_args():
		if a == "--bot":
			use_bot = true
		elif a == "--brain":
			use_brain = true
		elif a.begins_with("--port="):
			brain_port = int(a.substr(7))
		elif a == "--headless-run":
			headless_run = true
		elif a.begins_with("--chart="):
			chart_path = a.substr(8)
		elif a.begins_with("--replay="):
			replay_path = a.substr(9)
		elif a.begins_with("--offset="):
			audio_offset_ms = float(a.substr(9))
			offset_from_cli = true


func _physics_process(delta: float) -> void:
	if not running:
		return
	if use_brain:
		if brain_link == null:
			return
		brain_link.accept()
		if not brain_link.connected:
			queue_redraw()
			return   # freeze the clock until the brain shows up

	if audio_ready and audio_player.playing:
		# the audio clock jitters by a few tens of ms around the mix boundary;
		# forward-only keeps NoteSource's monotonic invariant intact
		now_ms = maxf(now_ms, _song_time_ms())
	else:
		now_ms += delta * 1000.0
	state.tick(now_ms)

	if use_bot:
		_drive_bot()
	elif use_brain:
		_drive_brain()
	else:
		_handle_keyboard()

	_update_body(delta)
	_drain_pending()
	_apply(judge.tick(now_ms, LANE_AIR if airborne else LANE_GROUND))
	hit_flash = maxf(0.0, hit_flash - delta * 3.0)
	for i in range(fx.size() - 1, -1, -1):
		if now_ms - fx[i]["t0"] > FX_LIFE_MS:
			fx.remove_at(i)

	for i in range(popups.size() - 1, -1, -1):
		if now_ms - popups[i]["at"] > 700.0:
			popups.remove_at(i)

	queue_redraw()

	if state.failed:
		_finish("failed")
	elif now_ms > chart.duration_ms():
		_finish("cleared")


func _apply(events: Array) -> void:
	for e in events:
		var etype: String = e.get("type", "")
		if etype in ["judge", "rapid_end"]:
			brain_feedback.append({
				"kind": etype,
				"note_id": e.get("note_id", -1),
				"grade": e.get("grade", -1),
				"complete": e.get("complete", false),
				"lane": e.get("lane", 0),
			})
		if headless_run and etype in ["judge", "rapid_end"]:
			print("JUDGE ", JSON.stringify({
				"kind": e.get("kind", ""), "lane": e.get("lane", 0),
				"grade": e.get("grade", -1), "delta": e.get("delta_ms", 0.0),
				"reason": e.get("reason", ""), "hits": e.get("hits", 0),
				"required": e.get("required", 0), "complete": e.get("complete", false),
				"at_ms": now_ms}))
		if etype == "rapid_hit" or etype == "rapid_end":
			var rfb := state.apply(e)
			hit_flash = 1.0
			if etype == "rapid_hit":
				fx.append({"kind": "rapid", "lane": 0, "grade": JudgeScript.Grade.PERFECT,
					"t0": now_ms, "y": (LANE_Y[0] + LANE_Y[1]) * 0.5})
			elif str(rfb.get("popup", "")) != "":
				popups.append({"text": rfb["popup"], "grade": rfb.get("grade", -1),
					"x": JUDGE_X, "y": (LANE_Y[0] + LANE_Y[1]) * 0.5 - 40.0,
					"at": now_ms})
			continue
		if etype != "judge":
			continue
		e["at_ms"] = now_ms
		var fb := state.apply(e)
		hit_flash = 1.0
		fx.append({"kind": "hit", "lane": e.get("lane", 0),
			"grade": e.get("grade", JudgeScript.Grade.MISS), "t0": now_ms})
		var lane: int = e.get("lane", 0)
		popups.append({
			"text": fb.get("popup", ""),
			"grade": fb.get("grade", -1),
			"x": JUDGE_X,
			"y": LANE_Y[lane] - 70.0,
			"at": now_ms,
		})


func _note_x(n: NoteData) -> float:
	var speed := (1152.0 - JUDGE_X) / scroll_ms
	return JUDGE_X + (n.hit_ms - now_ms) * speed


func _input(event: InputEvent) -> void:
	if use_bot or not running:
		return
	if event is InputEventKey:
		var k := event as InputEventKey
		var lane := -1
		if k.keycode == KEY_GROUND:
			lane = LANE_GROUND
		elif k.keycode == KEY_AIR:
			lane = LANE_AIR
		if lane < 0:
			return
		if k.pressed and not k.echo:
			_press(lane, "keyboard")
		elif not k.pressed:
			_release(lane, "keyboard")


func _press(lane: int, _who: String) -> void:
	# while airborne the character cannot reach the ground lane
	if lane == LANE_GROUND and airborne:
		return
	held[lane] = true
	fx.append({"kind": "press", "lane": lane, "grade": -1, "t0": now_ms})
	if replay_path != "":
		recorded.append({"t": now_ms, "action": "press", "lane": lane})
	_apply(judge.press(lane, now_ms))


func _release(lane: int, _who: String) -> void:
	held[lane] = false
	if replay_path != "":
		recorded.append({"t": now_ms, "action": "release", "lane": lane})
	_apply(judge.release(lane, now_ms))


## Pushes the visible note state and applies whatever the brain already answered.
func _drive_brain() -> void:
	if brain_link == null:
		return
	brain_link.accept()
	brain_link.send_state(now_ms, source.visible_payload(now_ms), brain_feedback)
	brain_feedback.clear()
	for e in brain_link.poll_events():
		if headless_run:
			print("EVENT ", JSON.stringify(e), " at ", now_ms)
		var lane: int = int(e.get("lane", 0))
		if e.has("at"):
			# timestamped: hold it until its moment so transport jitter never
			# reaches the judgement
			pending.append({"lane": lane, "action": str(e.get("action", "")),
				"at": float(e["at"])})
		else:
			_apply_action(lane, str(e.get("action", "")))


func _apply_action(lane: int, action: String) -> void:
	match action:
		"press":
			_press(lane, "brain")
		"release":
			_release(lane, "brain")


func _drain_pending() -> void:
	if pending.is_empty():
		return
	var due: Array = []
	var keep: Array = []
	for e in pending:
		if e["at"] <= now_ms:
			due.append(e)
		else:
			keep.append(e)
	pending = keep
	due.sort_custom(func(a, b): return a["at"] < b["at"])
	for e in due:
		_apply_action(e["lane"], e["action"])


## The body follows the air key: hold it to rise, release to fall back down.
func _update_body(delta: float) -> void:
	if use_bot:
		airborne = _bot_wants_air()
	elif use_brain:
		airborne = held[LANE_AIR]
	else:
		airborne = Input.is_physical_key_pressed(KEY_AIR)
	var target: float = LANE_Y[LANE_AIR] if airborne else LANE_Y[LANE_GROUND]
	char_y = lerpf(char_y, target, clampf(delta * 20.0, 0.0, 1.0))


## The bot lifts for ground traps, exactly like a player would.
func _bot_wants_air() -> bool:
	for n in chart.notes:
		if n.kind == NoteData.Kind.TRAP and n.lane == LANE_GROUND and not n.resolved:
			var d: float = n.hit_ms - now_ms
			if d < 260.0 and d > -30.0:
				return true
	return false


func _handle_keyboard() -> void:
	for lane in [LANE_GROUND, LANE_AIR]:
		var down := Input.is_physical_key_pressed(KEY_GROUND if lane == 0 else KEY_AIR)
		if down and not held[lane]:
			_press(lane, "keyboard")
		elif not down and held[lane]:
			_release(lane, "keyboard")


## The rule bot only reads NoteSource, exactly like a brain would.
func _drive_bot() -> void:
	var vis := source.visible(now_ms)
	for n in vis:
		var d: float = n.hit_ms - now_ms
		match n.kind:
			NoteData.Kind.TAP, NoteData.Kind.TRAP:
				if absf(d) <= BOT_WINDOW_MS and not n.resolved:
					if n.kind == NoteData.Kind.TRAP:
						continue
					_press(n.lane, "bot")
					_release(n.lane, "bot")
			NoteData.Kind.HOLD:
				if n.holding:
					if now_ms >= n.end_ms():
						_release(n.lane, "bot")
						bot_holding[n.lane] = null
				elif absf(d) <= BOT_WINDOW_MS and not n.resolved:
					_press(n.lane, "bot")
					bot_holding[n.lane] = n
			NoteData.Kind.RAPID:
				# mash every frame; the judge only counts one hit per 40 ms
				if now_ms >= n.hit_ms and now_ms <= n.end_ms():
					_press(n.lane, "bot")


func _finish(reason: String) -> void:
	if finished:
		return
	finished = true
	running = false
	if audio_player != null and audio_player.playing:
		audio_player.stop()
	var s := state.summary()
	s["reason"] = reason
	s["chart"] = chart.title
	if replay_path != "":
		var f := FileAccess.open(replay_path, FileAccess.WRITE)
		if f:
			f.store_string(JSON.stringify(recorded))
			f.close()
	print("RESULT " + JSON.stringify(s))
	if headless_run:
		get_tree().quit(0)


# ---------------------------------------------------------------- drawing ----

func _draw() -> void:
	if DisplayServer.get_name() == "headless":
		return
	if ThemeDB.fallback_font == null:
		return
	var w := 1152.0
	var h := 648.0
	draw_rect(Rect2(0, 0, w, h), COL_BG)

	# slow parallax stripes so the field feels alive
	var scroll := now_ms * 0.05
	for i in range(0, 16):
		var x: float = fmod(float(i) * 150.0 - scroll, 150.0 * 16.0) - 120.0
		draw_rect(Rect2(x, 0, 54, h), Color(1, 1, 1, 0.014))

	draw_rect(Rect2(0, LANE_Y[LANE_AIR] - LANE_H * 0.5, w, LANE_H), COL_AIR)
	draw_rect(Rect2(0, LANE_Y[LANE_GROUND] - LANE_H * 0.5, w, LANE_H), COL_GROUND)

	# lane edges
	for y in [LANE_Y[LANE_AIR] - LANE_H * 0.5, LANE_Y[LANE_AIR] + LANE_H * 0.5,
			LANE_Y[LANE_GROUND] - LANE_H * 0.5, LANE_Y[LANE_GROUND] + LANE_H * 0.5]:
		draw_line(Vector2(0, y), Vector2(w, y), Color(1, 1, 1, 0.05), 1.0)

	# judgement line: soft glow scaled by the last hit
	var glow: float = 0.10 + 0.55 * hit_flash
	draw_line(Vector2(JUDGE_X, 110), Vector2(JUDGE_X, h - 40),
		Color(COL_LINE.r, COL_LINE.g, COL_LINE.b, glow * 0.5), 16.0)
	draw_line(Vector2(JUDGE_X, 110), Vector2(JUDGE_X, h - 40),
		Color(COL_LINE.r, COL_LINE.g, COL_LINE.b, 0.55 + 0.45 * hit_flash), 3.0)
	draw_circle(Vector2(JUDGE_X, LANE_Y[LANE_AIR]), 9.0 + 4.0 * hit_flash, COL_LINE)
	draw_circle(Vector2(JUDGE_X, LANE_Y[LANE_GROUND]), 9.0 + 4.0 * hit_flash, COL_LINE)

	_draw_muse()

	for n in source.visible(maxf(now_ms, 0.0)):
		_draw_note(n)

	_draw_fx()
	_draw_hold_effect()

	var font := ThemeDB.fallback_font
	draw_string(font, Vector2(24, LANE_Y[LANE_AIR] - 74), "AIR",
		HORIZONTAL_ALIGNMENT_LEFT, -1, 16, Color(1, 1, 1, 0.28))
	draw_string(font, Vector2(24, LANE_Y[LANE_GROUND] + 62), "GROUND",
		HORIZONTAL_ALIGNMENT_LEFT, -1, 16, Color(1, 1, 1, 0.28))

	for p in popups:
		var age: float = now_ms - p["at"]
		var a: float = clampf(1.0 - age / 700.0, 0.0, 1.0)
		var c := COL_TEXT
		if p["grade"] == JudgeScript.Grade.PERFECT:
			c = Color("#facc15")
		elif p["grade"] == JudgeScript.Grade.GREAT:
			c = Color("#38bdf8")
		elif p["grade"] == JudgeScript.Grade.MISS:
			c = Color("#ef4444")
		c.a = a
		draw_string(font, Vector2(p["x"] - 40, p["y"] - age * 0.05),
			p["text"], HORIZONTAL_ALIGNMENT_LEFT, -1, 22, c)

	_draw_hud()


## Placeholder character: a silhouette plus a sabre that swings on combo milestones.
func _draw_muse() -> void:
	var base := Vector2(JUDGE_X - 46, char_y + 6)
	var bob: float = sin(now_ms * 0.004) * 3.0
	base.y += bob
	var body := Color("#e2e8f0")
	var dark := Color("#94a3b8")
	# shadow stays on the ground so the jump reads clearly
	var drop: float = clampf((LANE_Y[LANE_GROUND] - char_y) / (LANE_Y[LANE_GROUND] - LANE_Y[LANE_AIR]), 0.0, 1.0)
	draw_ellipse_shadow(Vector2(base.x, LANE_Y[LANE_GROUND] + 30), 22.0 - 8.0 * drop, 6.0 - 2.0 * drop)
	draw_circle(base + Vector2(0, -64), 15.0, body)
	draw_rect(Rect2(base.x - 12, base.y - 46, 24, 44), body)
	draw_rect(Rect2(base.x - 9, base.y - 6, 7, 26), dark)
	draw_rect(Rect2(base.x + 2, base.y - 6, 7, 26), dark)
	var swing: float = -0.5 + 0.25 * sin(now_ms * 0.006) + 0.5 * hit_flash
	var dir := Vector2(cos(swing), sin(swing))
	draw_line(base + Vector2(4, -44), base + Vector2(4, -44) + dir * 54.0,
		Color("#a5f3fc"), 4.0)


func draw_ellipse_shadow(center: Vector2, rx: float, ry: float) -> void:
	var pts := PackedVector2Array()
	for i in 20:
		var a: float = TAU * float(i) / 20.0
		pts.append(center + Vector2(cos(a) * rx, sin(a) * ry))
	draw_colored_polygon(pts, Color(0, 0, 0, 0.35))


## Expanding rings, a burst of rays on a hit, and a small pulse on any key press.
func _draw_fx() -> void:
	for f in fx:
		var age: float = now_ms - f["t0"]
		var k: float = clampf(age / FX_LIFE_MS, 0.0, 1.0)
		var pos := Vector2(JUDGE_X, f.get("y", LANE_Y[f["lane"]]))
		var fade: float = 1.0 - k

		if f["kind"] == "press":
			draw_arc(pos, 12.0 + 30.0 * k, 0, TAU, 28,
				Color(1, 1, 1, 0.30 * fade), 2.0)
			continue

		var col := Color("#ef4444")
		match f["grade"]:
			JudgeScript.Grade.PERFECT: col = Color("#facc15")
			JudgeScript.Grade.GREAT: col = Color("#38bdf8")
			JudgeScript.Grade.MISS: col = Color("#ef4444")

		var r1: float = 16.0 + 74.0 * k
		draw_arc(pos, r1, 0, TAU, 40, Color(col.r, col.g, col.b, 0.95 * fade), 3.0)
		draw_arc(pos, 10.0 + 44.0 * k, 0, TAU, 32, Color(col.r, col.g, col.b, 0.5 * fade), 2.0)

		for i in 8:
			var ang: float = TAU * float(i) / 8.0 + 0.4
			var dir := Vector2(cos(ang), sin(ang))
			draw_line(pos + dir * (r1 * 0.85), pos + dir * (r1 + 20.0 * fade),
				Color(col.r, col.g, col.b, 0.75 * fade), 2.0)

		# solid core flash for the first 120 ms
		if age >= 0.0 and age < 120.0:
			var a: float = clampf(1.0 - age / 120.0, 0.0, 1.0)
			draw_circle(pos, maxf(0.0, 7.0 + 10.0 * (1.0 - a)),
				Color(col.r, col.g, col.b, 0.9 * a))


func _draw_note(n: NoteData) -> void:
	var x := _note_x(n)
	var y: float = LANE_Y[n.lane]
	var sustained: bool = n.kind == NoteData.Kind.HOLD or n.kind == NoteData.Kind.RAPID

	# a sustained note stays on screen while it is being held, even after its head
	# has passed the line; only fully finished notes are culled
	if sustained:
		if n.resolved:
			return
		if _note_x_at(n.end_ms()) < JUDGE_X - 20.0:
			return
	else:
		if n.resolved or x < JUDGE_X - 40.0 or x > 1180.0:
			return

	# a rapid note is a single big enemy spanning both lanes; it slides in, then
	# parks on the judgement line for the length of the standoff
	if n.kind == NoteData.Kind.RAPID:
		_draw_rapid(n)
		return

	var col := COL_TAP
	match n.kind:
		NoteData.Kind.TAP: col = COL_TAP
		NoteData.Kind.HOLD: col = COL_HOLD
		NoteData.Kind.TRAP: col = COL_TRAP

	draw_circle(Vector2(x, y), NOTE_R + 6.0, Color(col.r, col.g, col.b, 0.18))

	match n.kind:
		NoteData.Kind.TAP:
			draw_circle(Vector2(x, y), NOTE_R, col)
			draw_arc(Vector2(x, y), NOTE_R, 0, TAU, 24, Color(1, 1, 1, 0.55), 2.0)
		NoteData.Kind.TRAP:
			var pts := PackedVector2Array([
				Vector2(x, y - NOTE_R), Vector2(x + NOTE_R, y + NOTE_R * 0.8),
				Vector2(x - NOTE_R, y + NOTE_R * 0.8)])
			draw_colored_polygon(pts, col)
			draw_arc(Vector2(x, y), NOTE_R + 8.0, 0, TAU, 28, Color(col.r, col.g, col.b, 0.35), 2.0)
		NoteData.Kind.HOLD:
			var head_x: float = clampf(x, JUDGE_X, 1152.0)
			var tail_x: float = clampf(_note_x_at(n.end_ms()), JUDGE_X, 1180.0)
			if tail_x > head_x:
				draw_rect(Rect2(head_x, y - 15, tail_x - head_x, 30),
					Color(col.r, col.g, col.b, 0.30))
				draw_rect(Rect2(head_x, y - 15, tail_x - head_x, 3),
					Color(col.r, col.g, col.b, 0.75))
			draw_rect(Rect2(head_x - 14, y - 20, 28, 40), col)


## The 连打 block: two lanes tall, parked on the line, with a fill meter.
func _draw_rapid(n: NoteData) -> void:
	var top: float = LANE_Y[LANE_AIR] - 76.0
	var bottom: float = LANE_Y[LANE_GROUND] + 76.0
	var height: float = bottom - top
	var centre_x: float = clampf(_note_x_at(n.hit_ms), JUDGE_X, 1152.0)
	var w := 96.0
	var rect := Rect2(centre_x - w * 0.5, top, w, height)

	var active: bool = now_ms >= n.hit_ms and now_ms <= n.end_ms()
	var pulse: float = 0.5 + 0.5 * sin(now_ms * 0.02)
	draw_rect(rect, Color(COL_GEAR.r, COL_GEAR.g, COL_GEAR.b, 0.22))
	draw_rect(rect, Color(COL_GEAR.r, COL_GEAR.g, COL_GEAR.b, 0.9), false, 3.0)

	# progress fills from the bottom as hits land
	if n.hits_required > 0:
		var frac: float = clampf(float(n.hits_done) / float(n.hits_required), 0.0, 1.0)
		var fh: float = height * frac
		draw_rect(Rect2(rect.position.x + 4, bottom - fh, w - 8, fh),
			Color(COL_GEAR.r, COL_GEAR.g, COL_GEAR.b, 0.45))

	if active:
		draw_arc(Vector2(centre_x, (top + bottom) * 0.5), w * 0.5 + 10.0 + 6.0 * pulse,
			0, TAU, 40, Color(1, 1, 1, 0.25), 2.0)

	var left_hits: int = maxi(0, n.hits_required - n.hits_done)
	draw_string(ThemeDB.fallback_font, Vector2(centre_x - 22, (top + bottom) * 0.5 + 8),
		"x%d" % left_hits, HORIZONTAL_ALIGNMENT_LEFT, -1, 26, Color(1, 1, 1, 0.95))


func _note_x_at(ms: float) -> float:
	var speed := (1152.0 - JUDGE_X) / scroll_ms
	return JUDGE_X + (ms - now_ms) * speed


## Feedback while a hold is actually being held: progress arc plus a pulse.
func _draw_hold_effect() -> void:
	for n in chart.notes:
		if n.kind != NoteData.Kind.HOLD or not n.holding:
			continue
		var pos := Vector2(JUDGE_X, LANE_Y[n.lane])
		var k: float = clampf((now_ms - n.hit_ms) / maxf(1.0, n.duration_ms), 0.0, 1.0)
		draw_arc(pos, 34.0, -PI / 2.0, -PI / 2.0 + TAU * k, 40, COL_HOLD, 4.0)
		var pulse: float = 0.5 + 0.5 * sin(now_ms * 0.022)
		draw_arc(pos, 42.0 + 7.0 * pulse, 0, TAU, 36,
			Color(COL_HOLD.r, COL_HOLD.g, COL_HOLD.b, 0.35), 2.0)
		draw_circle(pos, 6.0 + 3.0 * pulse, Color(COL_HOLD.r, COL_HOLD.g, COL_HOLD.b, 0.9))


func _draw_hud() -> void:
	var font := ThemeDB.fallback_font
	draw_string(font, Vector2(24, 40), "SCORE %d" % state.score, HORIZONTAL_ALIGNMENT_LEFT, -1, 26, COL_TEXT)
	draw_string(font, Vector2(24, 72), "COMBO %d" % state.combo, HORIZONTAL_ALIGNMENT_LEFT, -1, 22, COL_DIM)
	draw_string(font, Vector2(24, 100), "ACC %.1f%%" % (state.accuracy() * 100.0), HORIZONTAL_ALIGNMENT_LEFT, -1, 22, COL_DIM)

	var bar := Rect2(900, 28, 220, 14)
	draw_rect(bar, Color(1, 1, 1, 0.12))
	draw_rect(Rect2(bar.position, Vector2(bar.size.x * clampf(state.hp / 100.0, 0, 1), bar.size.y)),
		Color("#ef4444") if state.hp < 35 else Color("#22c55e"))
	draw_string(font, Vector2(900, 66), "HP %d" % int(state.hp), HORIZONTAL_ALIGNMENT_LEFT, -1, 18, COL_DIM)

	var fever := Rect2(900, 84, 220, 8)
	draw_rect(fever, Color(1, 1, 1, 0.10))
	draw_rect(Rect2(fever.position, Vector2(fever.size.x * clampf(state.fever / 100.0, 0, 1), fever.size.y)),
		Color("#f59e0b"))
	if state.fever_active:
		draw_string(font, Vector2(900, 116), "FEVER", HORIZONTAL_ALIGNMENT_LEFT, -1, 18, Color("#f59e0b"))

	var t := maxf(now_ms, 0.0) * 0.001
	draw_string(font, Vector2(520, 620), "%.2f s" % t, HORIZONTAL_ALIGNMENT_LEFT, -1, 18, COL_DIM)
	if use_bot:
		draw_string(font, Vector2(520, 40), "[BOT]", HORIZONTAL_ALIGNMENT_LEFT, -1, 20, COL_LINE)
	elif use_brain:
		var st: Dictionary = brain_link.stats() if brain_link != null else {}
		var tag := "[BRAIN]" if st.get("connected", false) else "[BRAIN: waiting]"
		draw_string(font, Vector2(520, 40), tag, HORIZONTAL_ALIGNMENT_LEFT, -1, 20, COL_LINE)
