class_name BrainLink
extends RefCounted
## Line-delimited JSON link to an external brain process.
##
## Godot is the server: the game must never block on the brain, so the game only
## pushes state and drains whatever actions have arrived. A late brain simply
## means fewer actions this frame, which is visible in the latency log.
##
## protocol (one JSON object per line):
##   game -> brain  {"t": 1234.5, "notes": [{"id","lane","kind","hit_at","duration","hits"}],
##                   "feedback": [{"kind","note_id","grade","complete","lane"}]}
##   feedback is optional and only present after a judgement since the last frame
##   brain -> game  {"events": [{"lane": 0, "action": "press"|"release"}]}

var server: TCPServer
var peer: StreamPeerTCP
var connected := false
var port := 8765

var _inbuf := ""
var _sent := 0
var _received := 0
var _last_state_ms := -1.0


func listen(p: int = 8765) -> bool:
	port = p
	server = TCPServer.new()
	var err := server.listen(port, "127.0.0.1")
	if err != OK:
		push_error("BrainLink: cannot listen on %d (error %d)" % [port, err])
		return false
	print("BrainLink: listening on 127.0.0.1:%d" % port)
	return true


func accept() -> void:
	if connected or server == null:
		return
	if not server.is_connection_available():
		return
	peer = server.take_connection()
	if peer == null:
		return
	peer.set_no_delay(true)
	connected = true
	print("BrainLink: brain connected")


func send_state(now_ms: float, notes: Array, feedback: Array = []) -> void:
	if not connected:
		return
	peer.poll()
	if peer.get_status() != StreamPeerTCP.STATUS_CONNECTED:
		_disconnect()
		return
	var payload := {"t": now_ms, "notes": notes}
	if not feedback.is_empty():
		payload["feedback"] = feedback
	var line := JSON.stringify(payload) + "\n"
	peer.put_data(line.to_utf8_buffer())
	_sent += 1
	_last_state_ms = now_ms


func poll_events() -> Array:
	if not connected:
		return []
	peer.poll()
	if peer.get_status() != StreamPeerTCP.STATUS_CONNECTED:
		_disconnect()
		return []
	var avail := peer.get_available_bytes()
	if avail > 0:
		var got = peer.get_partial_data(avail)
		if got[0] == OK:
			_inbuf += (got[1] as PackedByteArray).get_string_from_utf8()

	var events: Array = []
	while true:
		var idx := _inbuf.find("\n")
		if idx < 0:
			break
		var line := _inbuf.substr(0, idx)
		_inbuf = _inbuf.substr(idx + 1)
		if line.strip_edges() == "":
			continue
		var parsed = JSON.parse_string(line)
		if typeof(parsed) != TYPE_DICTIONARY:
			continue
		_received += 1
		for e in parsed.get("events", []):
			events.append(e)
	return events


func stats() -> Dictionary:
	return {"connected": connected, "sent": _sent, "received": _received,
		"port": port, "last_state_ms": _last_state_ms}


func _disconnect() -> void:
	connected = false
	if peer != null:
		peer.disconnect_from_host()
	peer = null


func close() -> void:
	_disconnect()
	if server != null:
		server.stop()
		server = null
