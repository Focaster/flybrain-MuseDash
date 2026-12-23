class_name PlayState
extends RefCounted
## Score, combo, HP, fever and accuracy.
##
## Consumes the events emitted by Judge so scoring rules live in one place and can
## beUnit-tested without a scene.

const HP_MAX := 100.0
const HP_MISS := 6.0
const HP_TRAP := 14.0
const HP_RECOVER := 0.4
const FEVER_MAX := 100.0
const FEVER_GAIN_PERFECT := 2.4
const FEVER_GAIN_GREAT := 1.2
const FEVER_DURATION_MS := 8000.0

var score: int = 0
var combo: int = 0
var max_combo: int = 0
var hp: float = HP_MAX
var fever: float = 0.0
var fever_active: bool = false

var perfect: int = 0
var great: int = 0
var miss: int = 0
var judged: int = 0
var weighted: float = 0.0

var failed: bool = false
var fever_until_ms: float = 0.0


func multiplier() -> float:
	var m := 1.0 + minf(float(combo), 100.0) / 100.0
	if fever_active:
		m *= 2.0
	return m


func accuracy() -> float:
	if judged == 0:
		return 0.0
	return weighted / float(judged)


func apply(event: Dictionary) -> Dictionary:
	var fb := {"popup": "", "grade": -1, "note_id": event.get("note_id", -1), "lane": event.get("lane", 0)}
	var etype: String = event.get("type", "")

	# 连打: every counted hit is 20 points and does not touch the combo, exactly
	# as the game does; a missing standoff costs 30 HP.
	if etype == "rapid_hit":
		score += int(event.get("points", 20))
		fever = minf(FEVER_MAX, fever + 0.6)
		return fb
	if etype == "rapid_end":
		if event.get("complete", false):
			score += int(event.get("bonus", 200))
			fb["popup"] = "RAPID!"
		elif int(event.get("hits", 0)) == 0:
			hp -= float(event.get("damage", 30))
			combo = 0
			fb["popup"] = "MISS"
			_check_fail()
		else:
			fb["popup"] = "END"
		return fb

	if etype != "judge":
		return fb

	var grade: int = event.get("grade", Judge.Grade.MISS)
	var reason: String = event.get("reason", "")
	fb["grade"] = grade

	if reason == "trap_hit":
		combo = 0
		hp -= HP_TRAP
		miss += 1
		judged += 1
		weighted += 0.0
		fb["popup"] = "TRAP!"
		_check_fail()
		return fb

	match grade:
		Judge.Grade.PERFECT:
			perfect += 1
			combo += 1
			score += int(100.0 * multiplier())
			weighted += 1.0
			hp = minf(HP_MAX, hp + HP_RECOVER)
			fever = minf(FEVER_MAX, fever + FEVER_GAIN_PERFECT)
			fb["popup"] = "PERFECT"
		Judge.Grade.GREAT:
			great += 1
			combo += 1
			score += int(60.0 * multiplier())
			weighted += 0.7
			fever = minf(FEVER_MAX, fever + FEVER_GAIN_GREAT)
			fb["popup"] = "GREAT"
		Judge.Grade.MISS:
			miss += 1
			combo = 0
			hp -= HP_MISS
			weighted += 0.0
			fb["popup"] = "MISS"
	judged += 1
	max_combo = maxi(max_combo, combo)
	_check_fail()
	return fb


func _check_fail() -> void:
	if hp <= 0.0 and not failed:
		failed = true
		hp = 0.0


func tick(now_ms: float) -> void:
	if fever_active:
		if now_ms >= fever_until_ms:
			fever_active = false
			fever = 0.0
	elif fever >= FEVER_MAX:
		fever_active = true
		fever_until_ms = now_ms + FEVER_DURATION_MS


func summary() -> Dictionary:
	return {
		"score": score,
		"max_combo": max_combo,
		"perfect": perfect,
		"great": great,
		"miss": miss,
		"accuracy": snappedf(accuracy() * 100.0, 0.1),
		"failed": failed,
		"hp": snappedf(hp, 0.1),
	}
