using MelonLoader;

[assembly: MelonInfo(typeof(HelloMod.HelloMod), "HelloMod", "0.1.0", "semu-shad")]
[assembly: MelonGame("PeroPeroGames", "MuseDash")]

namespace HelloMod
{
    /// <summary>Phase 0 probe: only proves the mod loads inside Muse Dash.</summary>
    public class HelloMod : MelonMod
    {
        public override void OnInitializeMelon()
        {
            MelonLogger.Msg("HELLO_PHASE0 from semu-shad mod");
        }
    }
}
