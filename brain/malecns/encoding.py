"""Note -> ALPN stimulation encoding, shared by training and the closed loop.

Per side the 343 ALPN neurons are split into four equal groups:
0 tap, 1 hold, 2 rapid, 3 hold-release.  A note drives its type group with a
ramp ending at the hit time; holds and rapids stay active for their duration;
a hold also gets a short "release now" burst issued RELEASE_LEAD_MS before the
end, compensating the network's ~100 ms response delay.
"""

FRAME_MS = 1000.0 / 60.0
TYPES = ("tap", "hold", "rapid")
CHANNELS = 4
RATE_HZ = 340.0
RAMP_MS = 320.0
RELEASE_LEAD_MS = 100.0
RELEASE_BURST_MS = 64.0
RAPID_PERIOD_MS = 50.0
RAPID_ON_MS = 20.0


def drive_channels(t_ms, hit_ms, kind, dur_ms):
    """Yield (channel, rate_hz) contributed by one note at time t_ms.

    Unknown kinds fall back to the tap channel (the game's mod also reports
    kinds we do not model, e.g. "boss").
    """
    rel = t_ms - hit_ms
    if -RAMP_MS <= rel <= 0.0:
        yield TYPES.index(kind) if kind in TYPES else 0, RATE_HZ * (1.0 + rel / RAMP_MS)
    elif kind == "hold" and 0.0 < rel <= dur_ms - RELEASE_LEAD_MS:
        yield 1, RATE_HZ
    elif kind == "rapid" and 0.0 < rel <= dur_ms and rel % RAPID_PERIOD_MS < RAPID_ON_MS:
        yield 2, RATE_HZ
    if (kind == "hold"
            and dur_ms - RELEASE_LEAD_MS <= rel < dur_ms - RELEASE_LEAD_MS + RELEASE_BURST_MS):
        yield 3, RATE_HZ
