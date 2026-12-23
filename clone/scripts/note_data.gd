class_name NoteData
extends RefCounted
## One playable object in a chart.
##
## Field names deliberately mirror what the Muse Dash adapter will later expose
## (time, lane, kind, duration, hit count), so the judge and the bot do not care
## which game produced the note.

enum Kind { TAP, HOLD, RAPID, TRAP }
enum Lane { GROUND, AIR }

var id: int = 0
var hit_ms: float = 0.0          # when the note must be struck
var lane: int = Lane.GROUND
var kind: int = Kind.TAP
var duration_ms: float = 0.0     # HOLD length / GEAR window length
var hits_required: int = 1       # GEAR only

# runtime state
var resolved: bool = false
var hits_done: int = 0
var holding: bool = false
var hold_since_ms: float = -1.0
var last_hit_ms: float = -1.0


func is_sustained() -> bool:
	return kind == Kind.HOLD or kind == Kind.RAPID


func end_ms() -> float:
	return hit_ms + duration_ms


func kind_name() -> String:
	match kind:
		Kind.TAP: return "tap"
		Kind.HOLD: return "hold"
		Kind.RAPID: return "rapid"
		Kind.TRAP: return "trap"
	return "?"


func lane_name() -> String:
	return "ground" if lane == Lane.GROUND else "air"
