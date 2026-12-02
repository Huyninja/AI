# Set 19 footage and combat timing

Reviewed on December 2, 2026. A pre-release recording shows the three abilities and gives reproducible intervals between visible effects. A live 19.1 fight with an identifiable patch, a visible game clock and readable mana was still missing at review time. The measured intervals below are seconds of video playback. The clock and build are essential to using them as live combat parameters.

## Footage and method

L万事达's November 24 champion showcase identifies each champion by portrait, Chinese name and ability text. The overlay reads “影像包含测试前版本的未完成动画与视觉特效”, meaning the footage includes unfinished animations and visual effects from a pre-test build. The fights use three-star champions with items. The vertical crop cuts off the round countdown. Playback speed relative to the game is unknown. [Original Huya showcase](https://www.huya.com/video/play/1134211402.html)

The publisher's metadata gives November 24 at 03:59:54 UTC. The 720 × 1280 source video starts at presentation time zero and contains 42,931 frames at 30 frames per second. The table uses zero-based frames on that timeline. To reproduce the frame numbers, seek to exactly 990 seconds for Ahri, 1241 seconds for Karthus or 1360 seconds for Neeko, decode without dropping frames, then add 29,700, 37,230 or 40,800 respectively to the local zero-based frame. For each endpoint, inspect the preceding frame as well. The bounds include frame sampling and ambiguity in the start of the faint Karthus telegraph. They do not cover unknown playback speed or changes to the live build.

| Champion | Visible start and end in the source video | Playback interval | What can be measured |
| --- | --- | --- | --- |
| Ahri | First pink ring at Ahri's feet at 16:34.767 (frame 29,843). First new blue 536 at the adjacent target at 16:35.467 (29,864). | 0.70 s, bounded by 0.67–0.73 s | Ring appearance to the first damage number in this volley. Additional fox-fires travel to the back line after that first hit. |
| Neeko | First purple projectile tip visible above the champion's bar at 22:41.533 (40,846). Target flashes and blue 223 appears at 22:41.933 (40,858). | 0.40 s, bounded by 0.37–0.43 s | Visible projectile flight to the first hit. The preceding shot cuts into the summon sequence. Neeko and the summoned fans overlap. |
| Karthus | First dark vertical column over the melee target at 20:45.367–20:45.467 (37,361–37,364). Blue 1,221 appears as the melee target dies at 20:46.233 (37,387). | 0.73–0.87 s | Telegraph to first displayed hit. The recording does not expose the command that started the cast or when attacks become available again. |
| Karthus on-kill recast | Blue 1,221 at 20:46.233 (37,387), then blue 957 and the death of the back-line target at 20:47.600 (37,428). | 1.37 s, bounded by 1.33–1.40 s | First displayed lethal hit to second displayed lethal hit, including any intervening target selection or animation. |

The two Karthus intervals have different starting events. Neither establishes his precise first-cast start-to-impact delay. For all three champions, a visible effect can outlast the action lock or start after a cast has begun.

At 17:12 the preview's Syndra card explicitly lists 300/450/720 first-hit spell damage and 110/165/265 bounce damage. The first-hit values differ from the 350/525/850 used by the launch scenario. The panel shows traits and spell damage and supplies neither a role label nor base attack damage. Ahri's preview shows the same kind of ability panel.

## Mana cadence and launch footage

The showcase has on-unit bars and item icons. It supplies neither a continuously visible numeric current-mana readout nor an itemless idle interval with a game clock. Attacks, spell activity, mana lock and UI rounding could each produce apparent steps in these bars. The recording cannot distinguish continuous regeneration from discrete one-second ticks. Riot's role table specifies the caster rate of two mana per second but gives no tick schedule. [Riot role and mana rules](https://teamfighttactics.leagueoflegends.com/en-us/news/game-updates/teamfight-tactics-patch-15-1-notes-2025/)

Riot's set overview links K/DA and Pentakill demonstration videos. It was published November 17, ahead of the December 2 launch. The video host declined delivery of the media streams in this environment. No frame measurements here come from those two clips. A live capture could resolve the remaining distinctions by including the patch identifier, countdown, unmodified unit, exact mana at several instants without an attack and, for Karthus, both the mana reset and target HP change. [Riot Set 19 overview](https://teamfighttactics.leagueoflegends.com/en-us/news/media/tft-set-19-prismatic-tour-overview/) · [K/DA clip](https://www.youtube.com/watch?v=0E_vmj8Adgc) · [Pentakill clip](https://www.youtube.com/watch?v=r69q82vu85s)
