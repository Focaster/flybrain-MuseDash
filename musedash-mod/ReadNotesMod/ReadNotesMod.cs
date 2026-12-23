using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Globalization;
using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Threading;
using HarmonyLib;
using Il2CppGameLogic;
using MelonLoader;
using Il2CppAssets.Scripts.GameCore.HostComponent;
using Il2CppFormulaBase;

[assembly: MelonInfo(typeof(ReadNotesMod.Core), "ReadNotesMod", "0.6.0", "semu-shad")]
[assembly: MelonGame("PeroPeroGames", "MuseDash")]

namespace ReadNotesMod
{
    /// <summary>
    /// Phase 1: read every note as the game spawns it and stream it as JSON lines
    /// on 127.0.0.1:8766. One TCP client; a reconnect replaces the old one.
    /// </summary>
    public class Core : MelonMod
    {
        private const int Port = 8766;

        private static StageBattleComponent _stage;
        private static readonly HashSet<string> _seen = new HashSet<string>();
        private static readonly ConcurrentQueue<string> _outbox = new ConcurrentQueue<string>();
        private static TcpListener _listener;
        private static TcpClient _client;
        private static float _clockAcc;
        private static int _sent;

        public override void OnInitializeMelon()
        {
            MelonLogger.Msg("ReadNotesMod ready (note-read 0.6, tcp {0})", Port);
            try
            {
                _listener = new TcpListener(IPAddress.Loopback, Port);
                _listener.Start();
                var thread = new Thread(AcceptLoop) { IsBackground = true };
                thread.Start();
                MelonLogger.Msg("listening on 127.0.0.1:{0}", Port);
            }
            catch (Exception e)
            {
                MelonLogger.Error("listen failed: " + e);
            }
        }

        public override void OnUpdate()
        {
            Drain();
            string scene = "";
            try
            {
                scene = UnityEngine.SceneManagement.SceneManager.GetActiveScene().name;
            }
            catch (Exception e)
            {
                MelonLogger.Error("scene: " + e);
            }
            if (_stage != null && scene != "GameMain")
            {
                _stage = null;
                Send("{\"ev\":\"stage_end\"}");
                MelonLogger.Msg("[STAGE] end (scene={0})", scene);
            }
            _clockAcc += UnityEngine.Time.deltaTime;
            if (_clockAcc >= 0.05f && _stage != null)
            {
                _clockAcc = 0f;
                try
                {
                    float t = _stage.timeFromMusicStart;
                    Send("{\"ev\":\"clock\",\"t\":" + Ms(t) + "}");
                }
                catch (Exception e)
                {
                    MelonLogger.Error("clock: " + e);
                }
            }
        }

        private static void Drain()
        {
            TcpClient c = _client;
            if (c == null)
            {
                return;
            }
            try
            {
                NetworkStream s = c.GetStream();
                while (_outbox.TryDequeue(out string line))
                {
                    byte[] b = Encoding.UTF8.GetBytes(line + "\n");
                    s.Write(b, 0, b.Length);
                    _sent++;
                }
            }
            catch (Exception e)
            {
                MelonLogger.Msg("adapter disconnected: " + e.Message);
                _client = null;
                try
                {
                    c.Close();
                }
                catch (Exception closeError)
                {
                    MelonLogger.Msg("close: " + closeError.Message);
                }
            }
        }

        private static void AcceptLoop()
        {
            while (true)
            {
                try
                {
                    TcpClient c = _listener.AcceptTcpClient();
                    c.NoDelay = true;
                    TcpClient old = _client;
                    _client = c;
                    if (old != null)
                    {
                        old.Close();
                    }
                    MelonLogger.Msg("adapter connected ({0})", c.Client.RemoteEndPoint);
                }
                catch (Exception e)
                {
                    MelonLogger.Error("accept: " + e);
                }
            }
        }

        private static void Send(string line)
        {
            _outbox.Enqueue(line);
        }

        private static string Ms(float seconds)
        {
            return (seconds * 1000f).ToString("F1", CultureInfo.InvariantCulture);
        }

        [HarmonyPatch(typeof(StageBattleComponent), "LoadMusicData")]
        public static class LoadMusicPatch
        {
            public static void Postfix(StageBattleComponent __instance)
            {
                _stage = __instance;
                _seen.Clear();
                try
                {
                    var raw = __instance.GetMusicData();
                    var sorted = __instance.GetSortedMusicData();
                    MelonLogger.Msg("[CHART] raw={0} sorted={1}",
                        raw == null ? -1 : raw.Count, sorted == null ? -1 : sorted.Count);
                    Send("{\"ev\":\"chart\",\"raw\":" + (raw == null ? -1 : raw.Count)
                         + ",\"sorted\":" + (sorted == null ? -1 : sorted.Count) + "}");
                    if (sorted == null)
                    {
                        return;
                    }
                    int n = Math.Min(sorted.Count, 12);
                    for (int i = 0; i < n; i++)
                    {
                        MusicData m = sorted[i];
                        if (m == null)
                        {
                            continue;
                        }
                        MelonLogger.Msg(
                            "[CHART#{0}] tick={1} air={2} type={3} long={4} mul={5} double={6} boss={7}",
                            i, m.tick, m.isAir, m.noteData, m.isLongPressType, m.isMul, m.isDouble, m.isBossNote);
                    }
                }
                catch (Exception e)
                {
                    MelonLogger.Error("[CHART] " + e);
                }
            }
        }

        [HarmonyPatch(typeof(BattleEnemyManager), "CreateBattleEnemy")]
        public static class EnemyCreatePatch
        {
            public static void Postfix(BattleEnemyManager __instance, int __0)
            {
                string key = "e" + __0;
                if (!_seen.Add(key))
                {
                    return; // Harmony may invoke this twice for one call
                }
                string uid;
                try
                {
                    uid = __instance.GetNodeUidByIdx(__0) ?? "";
                }
                catch (Exception e)
                {
                    uid = "ERR:" + e.GetType().Name;
                }
                MusicData md = null;
                try
                {
                    md = _stage == null ? null : _stage.GetMusicDataByIdx(__0);
                }
                catch (Exception e)
                {
                    MelonLogger.Error("[NOTE] GetMusicDataByIdx: " + e);
                }
                if (md == null)
                {
                    MelonLogger.Msg("[NOTE] idx={0} uid={1} md=null", __0, uid);
                    return;
                }
                try
                {
                    float tfs = _stage.timeFromMusicStart;
                    string kind = md.isMul ? "rapid" : md.isLongPressType ? "hold" : "tap";
                    if (md.isBossNote)
                    {
                        kind = "boss";
                    }
                    float hitSec = float.Parse(md.tick.ToString(), CultureInfo.InvariantCulture);
                    float hitMs = hitSec * 1000f;
                    string cfgType = "";
                    string cfgBms = "";
                    string cfgJump = "";
                    try
                    {
                        NoteConfigData c = md.noteData;
                        if (c != null)
                        {
                            cfgType = c.type.ToString();
                            cfgBms = c.bmsUid.ToString();
                            cfgJump = c.jumpNote.ToString();
                        }
                    }
                    catch (Exception e)
                    {
                        MelonLogger.Error("[NOTE] cfg: " + e);
                    }
                    Send(string.Format(CultureInfo.InvariantCulture,
                        "{{\"ev\":\"note\",\"idx\":{0},\"uid\":\"{1}\",\"hit_ms\":{2},\"now_ms\":{3},\"lane\":\"{4}\",\"kind\":\"{5}\",\"long_ptick\":\"{6}\",\"mul\":{7},\"double\":{8},\"long_num\":{9},\"cfg_type\":\"{10}\",\"cfg_bms\":\"{11}\",\"jump\":\"{12}\",\"lp_start\":{13},\"lp_end\":{14},\"lp_cnt\":{15},\"dt\":{16}}}",
                        __0, uid, hitMs.ToString("F1", CultureInfo.InvariantCulture), Ms(tfs),
                        md.isAir ? "air" : "ground", kind,
                        md.longPressPTick,
                        md.isMul ? "true" : "false", md.isDouble ? "true" : "false", md.longPressNum,
                        cfgType, cfgBms, cfgJump,
                        md.isLongPressStart ? "true" : "false",
                        md.isLongPressEnd ? "true" : "false",
                        md.longPressCount,
                        ((float)md.dt).ToString(CultureInfo.InvariantCulture)));
                    if (kind == "hold" || kind == "rapid")
                    {
                        try
                        {
                            MelonLogger.Msg("[EXTRA] idx={0} lpEnd={1} lpStart={2} lpCnt={3} endIdx={4} dt={5} showTick={6} lpIng={7}",
                                __0, md.isLongPressEnd, md.isLongPressStart, md.longPressCount,
                                md.endIndex, md.dt, md.showTick, md.isLongPressing);
                        }
                        catch (Exception e)
                        {
                            MelonLogger.Error("[EXTRA] " + e);
                        }
                    }
                }
                catch (Exception e)
                {
                    MelonLogger.Error("[NOTE] send: " + e);
                }
            }
        }

        [HarmonyPatch(typeof(BattleEnemyManager), "SetPlayResult")]
        public static class JudgePatch
        {
            public static void Prefix(BattleEnemyManager __instance, int __0, byte __1, bool __2, bool __3, bool __4)
            {
                Send("{\"ev\":\"judge\",\"idx\":" + __0 + ",\"result\":" + __1
                     + ",\"b1\":" + (__2 ? "true" : "false")
                     + ",\"b2\":" + (__3 ? "true" : "false")
                     + ",\"b3\":" + (__4 ? "true" : "false") + "}");
                MelonLogger.Msg("[JUDGE] idx={0} result={1} b={2},{3},{4}", __0, __1, __2, __3, __4);
            }
        }
    }
}
