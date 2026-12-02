# Windows launch build and client data provenance

Riot's public release service lists Windows build `19.1.0.6056524` on the VN2 live channel. Riot's manifest IDs for live and preview differ. To establish how far evidence from a build-labelled client extraction transfers, I compared the content indexes for the two releases on December 2, 2026. [VN2 live version set](https://sieve.services.riotcdn.net/api/v1/products/teamfighttactics/version-sets/live-VN2?q%5Bplatform%5D=windows) · [Riot live manifest](https://teamfighttactics.secure.dyn.riotcdn.net/channels/public/releases/EB87D6806DA5CAAB.manifest) · [Riot preview manifest](https://teamfighttactics.secure.dyn.riotcdn.net/channels/public/releases/531D4B0E09D27E8A.manifest)

For each listed `.utoc` under `TFT/Content/Paks/`, I reconstructed the public index from the ordered chunks in the corresponding Riot manifest. In the Unreal version-8 index, I paired each 12-byte chunk ID in the ID table with the 20-byte content hash in the corresponding 24-byte metadata entry. The complete dictionaries compared equal between the two channels. Each ID was unique within its index and every content hash was nonzero. Each fingerprint below is SHA-256 over the concatenation of raw ID and raw content hash for every entry, sorted by raw ID. [CommunityDragon RMAN reader](https://github.com/CommunityDragon/CDTB/blob/master/cdtb/patcher.py) · [Unreal index reader and metadata layout](https://github.com/trumank/retoc/blob/master/retoc/src/lib.rs)

| Index basename | Matching IDs and content hashes | Fingerprint on both channels |
|---|---:|---|
| pakchunk1-WindowsClient.utoc | 712,877 / 712,877 | `e424f5dedea796b1256b75f00eff7c9ed8754da2b2c951b27d32f5fb35bfff8f` |
| pakchunk0-WindowsClient.utoc | 1,491 / 1,491 | `3392f327ccdb8f6d11a9f371d36291cc652b0040b0c00e26e0437cfd05ffc99f` |
| global.utoc | 1 / 1 | `13f4642548d7d4366b20ecf63e916e28d50e5146f7f7821f410532fa32924bfc` |
| pakchunk1-en_US-WindowsClient.utoc | 5 / 5 | `f371b32a520cd133e80b6eab1b59a268d19d8e5326dd1f3caf6777b45b2223e7` |

The comparison establishes matching indexed content in those four containers on **this build**. The numerical fields cited in the unit audit come from published transcriptions of game data. A hash comparison cannot validate a publisher's choice of field, star level, or interpretation, or establish the absence of server-side overrides. Earlier preview builds and unversioned footage need their own evidence. [Build-labelled Syndra card](https://tft.ninja/sets/19/units/syndra) · [Build-labelled Ahri card](https://tft.ninja/sets/19/units/ahri)
