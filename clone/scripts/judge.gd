class_name Judge
extends RefCounted
## Timing judgement for every note kind.
##
## Pure logic: no nodes, no rendering, no timers. `press`, `release` and `tick`
## take an explicit millisecond timestamp and return events, which makes the whole
## system deterministic and testable headlessly (and lets a recorded replay feed
## the exact same timestamps).

enum Grade { PERFECT, GREAT, MISS }

const PERFECT_MS := 45.0
const GREAT_MS := 90.0
const MISS_MS := 120.0
const HOLD_RELEASE_GRACE_MS := 60.0
# A gear step is ~100 ms apart; a window as wide as MISS_MS would let mashing
# clear the whole gear, so gear hits allow only a little early and some late.
const GEAR_EARLY_MS := 25.0
const GEAR_LATE_MS := 90.0
# rapid ("连打") notes: a standoff where every 40 ms of holding counts as one hit
const RAPID_MIN_GAP_MS := 40.0
const RAPID_POINTS := 20
const RAPID_BONUS := 200
const RAPID_MISS_DAMAGE := 30.0

var chart: SongChart


func _init(c: SongChart) -> void:
	chart = c


static func grade_for(delta_ms: float) -> int:
	var d := absf(delta_ms)
	if d <= PERFECT_MS:
		return Grade.PERFECT
	if d <= GREAT_MS:
		return Grade.GREAT
	return Grade.MISS


func _event(note: NoteData, grade: int, delta: float, reason: String) -> Dictionary:
	return {
		"type": "judge",
		"note_id": note.id,
		"kind": note.kind,
		"lane": note.lane,
		"grade": grade,
		"delta_ms": delta,
		"reason": reason,
		"at_ms": 0.0,
	}


## Nearest unresolved note in `lane` whose start is within the miss window.
## Rapid notes never get here: press() consumes them before matching.
func _candidate(lane: int, at_ms: float) -> NoteData:
	var best: NoteData = null
	var best_d := INF
	for n in chart.notes:
		if n.resolved or n.lane != lane:
			continue
		if n.kind == NoteData.Kind.TRAP or n.kind == NoteData.Kind.RAPID:
			continue
		var d := absf(at_ms - n.hit_ms)
		if d <= MISS_MS and d < best_d:
			best = n
			best_d = d
	return best


## Gear / hold that is still open on this lane (already started).
func _open_sustained(lane: int) -> NoteData:
	for n in chart.notes:
		if n.resolved or n.lane != lane:
			continue
		if n.kind == NoteData.Kind.HOLD and n.holding:
			return n
	return null


## A rapid note currently in its standoff window, whichever lane was pressed.
func _active_rapid(at_ms: float) -> NoteData:
	for n in chart.notes:
		if n.resolved or n.kind != NoteData.Kind.RAPID:
			continue
		if at_ms >= n.hit_ms and at_ms <= n.end_ms():
			return n
	return null


func _rapid_event(n: NoteData, type: String, complete: bool) -> Dictionary:
	return {
		"type": type,
		"note_id": n.id,
		"lane": -1,
		"complete": complete,
		"hits": n.hits_done,
		"required": n.hits_required,
		"points": RAPID_POINTS,
		"bonus": RAPID_BONUS,
		"damage": RAPID_MISS_DAMAGE,
	}


func press(lane: int, at_ms: float) -> Array:
	var events: Array = []

	# a rapid note swallows presses from either lane while its standoff lasts
	var rapid := _active_rapid(at_ms)
	if rapid != null:
		_rapid_hit(rapid, at_ms, events)
		return events

	var cand := _candidate(lane, at_ms)
	if cand == null:
		return events

	var delta := at_ms - cand.hit_ms
	var g := grade_for(delta)

	match cand.kind:
		NoteData.Kind.TAP:
			cand.resolved = true
			events.append(_event(cand, g, delta, "tap"))
		NoteData.Kind.HOLD:
			cand.holding = true
			cand.hold_since_ms = at_ms
			events.append(_event(cand, g, delta, "hold_start"))
	return events


func _rapid_hit(n: NoteData, at_ms: float, events: Array) -> void:
	if n.resolved:
		return
	# one counted hit per 40 ms of standoff, judged from elapsed time rather than
	# from the previous press, so the 60 Hz frame grid cannot throttle the count
	var allowed: int = int(floor((at_ms - n.hit_ms) / RAPID_MIN_GAP_MS)) + 1
	if n.hits_done >= allowed:
		return
	n.hits_done += 1
	n.last_hit_ms = at_ms
	events.append(_rapid_event(n, "rapid_hit", false))
	if n.hits_done >= n.hits_required:
		n.resolved = true
		events.append(_rapid_event(n, "rapid_end", true))


func release(lane: int, at_ms: float) -> Array:
	var events: Array = []
	for n in chart.notes:
		if n.resolved or n.lane != lane:
			continue
		if n.kind == NoteData.Kind.HOLD and n.holding:
			n.holding = false
			var delta := at_ms - n.end_ms()
			if delta < -HOLD_RELEASE_GRACE_MS:
				n.resolved = true
				events.append(_event(n, Grade.MISS, delta, "hold_released_early"))
			else:
				n.resolved = true
				events.append(_event(n, grade_for(delta), delta, "hold_end"))
	return events


## Expire notes that are past their window without being resolved.
## `player_lane` is where the character actually is: a trap only hurts when the
## character is in the same lane as it passes the judgement line.
func tick(now_ms: float, player_lane: int = -1) -> Array:
	var events: Array = []
	for n in chart.notes:
		if n.resolved:
			continue
		match n.kind:
			NoteData.Kind.TRAP:
				if now_ms >= n.hit_ms:
					n.resolved = true
					if player_lane == n.lane:
						events.append(_event(n, Grade.MISS, 0.0, "trap_hit"))
			NoteData.Kind.TAP:
				if now_ms - n.hit_ms > MISS_MS:
					n.resolved = true
					events.append(_event(n, Grade.MISS, now_ms - n.hit_ms, "expired"))
			NoteData.Kind.HOLD:
				if n.holding and now_ms >= n.end_ms():
					n.holding = false
					n.resolved = true
					events.append(_event(n, Grade.PERFECT, 0.0, "hold_complete"))
				elif not n.holding and now_ms - n.hit_ms > MISS_MS:
					n.resolved = true
					events.append(_event(n, Grade.MISS, now_ms - n.hit_ms, "expired"))
			NoteData.Kind.RAPID:
				# the standoff ends: whatever was not hit is simply lost
				if now_ms >= n.end_ms():
					n.resolved = true
					events.append(_rapid_event(n, "rapid_end", false))
	return events


func all_resolved() -> bool:
	for n in chart.notes:
		if not n.resolved:
			return false
	return true
