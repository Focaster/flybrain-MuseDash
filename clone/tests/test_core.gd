extends SceneTree
## Headless verification of the judgement / scoring core.
## Run: godot --headless --path <project> --script res://tests/test_core.gd

const ChartScript = preload("res://scripts/song_chart.gd")
const JudgeScript = preload("res://scripts/judge.gd")
const StateScript = preload("res://scripts/play_state.gd")
const SourceScript = preload("res://scripts/note_source.gd")

var _fails: int = 0
var _checks: int = 0


func ok(cond: bool, label: String) -> void:
	_checks += 1
	if not cond:
		_fails += 1
		print("  FAIL  ", label)
	else:
		print("  ok    ", label)


func eq(a, b, label: String) -> void:
	_checks += 1
	if a != b:
		_fails += 1
		print("  FAIL  %s  (got %s, want %s)" % [label, str(a), str(b)])
	else:
		print("  ok    ", label)


func make_chart(notes: Array) -> Variant:
	return ChartScript.from_dict({
		"title": "t", "bpm": 120.0, "offset_ms": 0.0,
		"difficulty": "easy", "scroll_ms": 1000.0, "notes": notes,
	})


func _initialize() -> void:
	print("== tap timing ==")
	var c = make_chart([{"t": 1000.0, "lane": "ground", "kind": "tap"}])
	var j = JudgeScript.new(c)
	var ev = j.press(0, 1010.0)
	eq(ev.size(), 1, "tap press yields one event")
	eq(ev[0]["grade"], JudgeScript.Grade.PERFECT, "10 ms is PERFECT")

	c = make_chart([{"t": 1000.0, "lane": "ground", "kind": "tap"}])
	j = JudgeScript.new(c)
	eq(j.press(0, 1070.0)[0]["grade"], JudgeScript.Grade.GREAT, "70 ms is GREAT")

	c = make_chart([{"t": 1000.0, "lane": "ground", "kind": "tap"}])
	j = JudgeScript.new(c)
	eq(j.press(0, 1100.0)[0]["grade"], JudgeScript.Grade.MISS, "100 ms is MISS")

	print("== empty press ==")
	c = make_chart([{"t": 1000.0, "lane": "ground", "kind": "tap"}])
	j = JudgeScript.new(c)
	eq(j.press(0, 500.0).size(), 0, "press far from any note does nothing")

	print("== expiry ==")
	c = make_chart([{"t": 1000.0, "lane": "ground", "kind": "tap"}])
	j = JudgeScript.new(c)
	var evx = j.tick(1400.0)
	eq(evx[0]["grade"], JudgeScript.Grade.MISS, "un-hit tap expires as MISS")
	ok(j.all_resolved(), "everything resolved after expiry")

	print("== hold ==")
	c = make_chart([{"t": 1000.0, "lane": "air", "kind": "hold", "dur": 500.0}])
	j = JudgeScript.new(c)
	j.press(1, 1000.0)
	eq(j.release(1, 1200.0)[0]["reason"], "hold_released_early", "early release is punished")

	c = make_chart([{"t": 1000.0, "lane": "air", "kind": "hold", "dur": 500.0}])
	j = JudgeScript.new(c)
	j.press(1, 1000.0)
	var evh = j.tick(1500.0)
	eq(evh[0]["reason"], "hold_complete", "holding to the end completes")
	eq(evh[0]["grade"], JudgeScript.Grade.PERFECT, "completed hold is PERFECT")

	print("== rapid (连打) ==")
	c = make_chart([{"t": 1000.0, "lane": "air", "kind": "rapid", "dur": 400.0}])
	j = JudgeScript.new(c)
	var need: int = j.chart.notes[0].hits_required
	eq(need, 8, "a 400 ms standoff targets 8 hits at 60 Hz cadence")
	var first = j.press(0, 1000.0)
	eq(first[0]["type"], "rapid_hit", "pressing during the standoff counts a hit")
	var too_soon = j.press(0, 1020.0)
	eq(too_soon.size(), 0, "a second press within 40 ms is ignored")
	eq(j.press(0, 1045.0)[0]["type"], "rapid_hit", "after 40 ms another hit counts")

	c = make_chart([{"t": 0.0, "lane": "air", "kind": "rapid", "dur": 400.0}])
	j = JudgeScript.new(c)
	need = j.chart.notes[0].hits_required
	var done = []
	for i in need:
		done = j.press(0, 40.0 * float(i))
	eq(done[done.size() - 1]["type"], "rapid_end", "all hits ends the standoff early")
	eq(done[done.size() - 1]["complete"], true, "early completion is flagged")

	c = make_chart([{"t": 0.0, "lane": "air", "kind": "rapid", "dur": 400.0}])
	j = JudgeScript.new(c)
	var ended = j.tick(400.0)
	eq(ended[0]["type"], "rapid_end", "timeout also ends the standoff")
	eq(ended[0]["complete"], false, "timeout is not a completion")

	print("== trap (positional) ==")
	c = make_chart([{"t": 1000.0, "lane": "ground", "kind": "trap"}])
	j = JudgeScript.new(c)
	eq(j.press(0, 1000.0).size(), 0, "pressing does not detonate a trap")
	var evt = j.tick(1000.0, 0)
	eq(evt[0]["reason"], "trap_hit", "standing in the trap lane hurts")

	c = make_chart([{"t": 1000.0, "lane": "ground", "kind": "trap"}])
	j = JudgeScript.new(c)
	eq(j.tick(1000.0, 1).size(), 0, "being in the other lane avoids the trap")
	ok(j.all_resolved(), "avoided trap leaves the field")

	c = make_chart([{"t": 1000.0, "lane": "air", "kind": "trap"}])
	j = JudgeScript.new(c)
	eq(j.tick(1000.0, 1)[0]["reason"], "trap_hit", "air trap hurts when airborne")

	print("== scoring ==")
	var st = StateScript.new()
	st.apply({"type": "judge", "grade": JudgeScript.Grade.PERFECT, "reason": "tap", "lane": 0, "note_id": 0})
	st.apply({"type": "judge", "grade": JudgeScript.Grade.PERFECT, "reason": "tap", "lane": 0, "note_id": 1})
	eq(st.combo, 2, "combo counts up")
	ok(st.score > 200, "score grows with combo")
	st.apply({"type": "judge", "grade": JudgeScript.Grade.MISS, "reason": "tap", "lane": 0, "note_id": 2})
	eq(st.combo, 0, "miss resets combo")
	eq(st.max_combo, 2, "max combo remembered")

	var st2 = StateScript.new()
	st2.apply({"type": "judge", "grade": JudgeScript.Grade.MISS, "reason": "trap_hit", "lane": 0, "note_id": 0})
	ok(st2.hp < 100.0, "trap costs HP")

	print("== note source (anti peek) ==")
	c = make_chart([
		{"t": 2000.0, "lane": "ground", "kind": "tap"},
		{"t": 5000.0, "lane": "ground", "kind": "tap"},
	])
	var src = SourceScript.new(c, 1000.0)
	eq(src.visible(0.0).size(), 0, "nothing visible before scroll-in")
	var vis = src.visible(1000.0)
	eq(vis.size(), 1, "first note appears exactly at hit-1000")
	eq(vis[0].id, 0, "the visible note is the first one")
	eq(src.visible(4500.0).size(), 1, "second note alone is visible at 4500")
	var audit = src.verify_audit()
	eq(audit["violations"], 0, "audit finds no early exposure")

	print("")
	print("checks=%d  failures=%d" % [_checks, _fails])
	quit(1 if _fails > 0 else 0)
