class_name SongChart
extends RefCounted
## Chart container + JSON loader.
##
## Chart JSON (identical shape to what the Muse Dash adapter must produce):
## {
##   "title": "...", "bpm": 120.0, "offset_ms": 0.0, "difficulty": "easy",
##   "scroll_ms": 1300.0,
##   "notes": [{"t": 1000.0, "lane": "ground", "kind": "tap"},
##             {"t": 2000.0, "lane": "air", "kind": "hold", "dur": 480.0},
##             {"t": 3000.0, "lane": "ground", "kind": "gear", "dur": 800.0, "hits": 6},
##             {"t": 4000.0, "lane": "air", "kind": "trap"}]
## }

var title: String = ""
var bpm: float = 120.0
var offset_ms: float = 0.0
var difficulty: String = "easy"
var scroll_ms: float = 1300.0
var audio: String = ""
var notes: Array[NoteData] = []


static func lane_from_string(s: String) -> int:
	return NoteData.Lane.AIR if s.to_lower() == "air" else NoteData.Lane.GROUND


static func kind_from_string(s: String) -> int:
	match s.to_lower():
		"hold": return NoteData.Kind.HOLD
		"rapid", "gear": return NoteData.Kind.RAPID
		"trap": return NoteData.Kind.TRAP
	return NoteData.Kind.TAP


static func from_dict(d: Dictionary) -> SongChart:
	var c := SongChart.new()
	c.title = str(d.get("title", "untitled"))
	c.bpm = float(d.get("bpm", 120.0))
	c.offset_ms = float(d.get("offset_ms", 0.0))
	c.difficulty = str(d.get("difficulty", "easy"))
	c.scroll_ms = float(d.get("scroll_ms", 1300.0))
	c.audio = str(d.get("audio", ""))
	var raw: Array = d.get("notes", [])
	var idx := 0
	for item in raw:
		var n := NoteData.new()
		n.id = idx
		n.hit_ms = float(item.get("t", 0.0))
		n.lane = lane_from_string(str(item.get("lane", "ground")))
		n.kind = kind_from_string(str(item.get("kind", "tap")))
		n.duration_ms = float(item.get("dur", 0.0))
		n.hits_required = int(item.get("hits", 1))
		if n.kind == NoteData.Kind.HOLD and n.duration_ms <= 0.0:
			n.duration_ms = 400.0
		if n.kind == NoteData.Kind.RAPID:
			# one counted hit per 40 ms, but a 60 Hz input can only land one every
			# ~50 ms, so the "full" target is set from the reachable cadence
			if n.duration_ms <= 0.0:
				n.duration_ms = 1200.0
			n.hits_required = maxi(1, int(round(n.duration_ms / 50.0)))
		c.notes.append(n)
		idx += 1
	c.notes.sort_custom(func(a, b): return a.hit_ms < b.hit_ms)
	# ids follow chart order after sorting so replays are stable
	for i in c.notes.size():
		c.notes[i].id = i
	return c


static func load_file(path: String) -> SongChart:
	if not FileAccess.file_exists(path):
		push_error("chart not found: " + path)
		return null
	var text := FileAccess.get_file_as_string(path)
	var parsed = JSON.parse_string(text)
	if typeof(parsed) != TYPE_DICTIONARY:
		push_error("chart is not a JSON object: " + path)
		return null
	return from_dict(parsed)


func duration_ms() -> float:
	var end := 0.0
	for n in notes:
		end = maxf(end, n.end_ms())
	return end + 1500.0


func count_of_kind(kind: int) -> int:
	var c := 0
	for n in notes:
		if n.kind == kind:
			c += 1
	return c
