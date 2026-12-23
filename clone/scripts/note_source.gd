class_name NoteSource
extends RefCounted
## The only legal way to look at the chart during play.
##
## Notes become visible `scroll_ms` before they must be hit and disappear shortly
## after their window closes. The cursor only moves forward and time may not go
## backwards, so a caller physically cannot read a note before it would be on
## screen. Every frame is logged so the run can be audited afterwards.

const ALIVE_GRACE_MS := 400.0

var chart: SongChart
var scroll_ms: float
var last_t: float = -1e12
var cursor: int = 0
var audit: Array = []


func _init(c: SongChart, scroll: float = 1300.0) -> void:
	chart = c
	scroll_ms = scroll


func reset() -> void:
	cursor = 0
	last_t = -1e12
	audit.clear()


## Notes that are on screen at `now_ms`, oldest first.
func visible(now_ms: float) -> Array:
	if now_ms < last_t - 0.001:
		push_error("NoteSource.visible: time went backwards (%.1f -> %.1f)" % [last_t, now_ms])
		return []
	last_t = now_ms

	while cursor < chart.notes.size() and chart.notes[cursor].hit_ms - scroll_ms <= now_ms:
		cursor += 1

	var out: Array = []
	var i := cursor - 1
	while i >= 0:
		var n: NoteData = chart.notes[i]
		if n.end_ms() + ALIVE_GRACE_MS < now_ms:
			break
		out.push_front(n)
		i -= 1

	var ids: Array = []
	for n in out:
		ids.append(n.id)
	audit.append({"t": now_ms, "ids": ids})
	return out


## Game-agnostic snapshot handed to the brain bridge.
func visible_payload(now_ms: float) -> Array:
	var payload: Array = []
	for n in visible(now_ms):
		payload.append({
			"id": n.id,
			"lane": n.lane_name(),
			"kind": n.kind_name(),
			"hit_at": n.hit_ms,
			"duration": n.duration_ms,
			"hits": n.hits_required,
		})
	return payload


## Verifies that no note was ever exposed before its own scroll-in time.
func verify_audit() -> Dictionary:
	var by_id := {}
	for n in chart.notes:
		by_id[n.id] = n
	var violations: Array = []
	for entry in audit:
		var t: float = entry["t"]
		for id in entry["ids"]:
			var n = by_id.get(id)
			if n == null:
				continue
			if t < n.hit_ms - scroll_ms - 0.001:
				violations.append({"t": t, "id": id, "hit_at": n.hit_ms})
	return {"frames": audit.size(), "violations": violations.size(), "detail": violations}
