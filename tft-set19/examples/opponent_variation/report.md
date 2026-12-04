# Opponent positioning variation (development seeds)

```
python -m tft_set19.opponent_variation compare
python -m tft_set19.opponent_variation episode --seed 970000
```

```
Opponent positioning variation: lobbies/full_board_dev_4-5_to_5-1.json, lobby seeds 970000-970063 (64 matched pairs; 64 comparable, both arms reaching their stop)
Baseline: the fixture's scripted policies. Varied: + lobbies/opponent_positioning_dev.json (weights {'stay': 1, 'carry_corner': 1, 'front_spread': 1}, behavior_seed = lobby seed); coach holds at every decision in both arms.
Behaviours and weights are training assumptions, with no claim about real player frequencies.

Unsupported (named, excluded from the comparison): none
Assigned over 448 scripted seat-episodes: {'carry_corner': 158, 'front_spread': 156, 'stay': 134}
Moves: 271 in the varied arm ({'4-5': 230, '4-6': 24, '4-7': 17}), 0 in the baseline; 233 seat-episodes moved (by behaviour {'carry_corner': 158, 'front_spread': 75}), in 64 of 64 episodes
Fielded formations at settlement differ in 64 of 64 episodes (435 seat-rounds); formations at the 5-1 stop differ in 61 of 64
Non-move planning actions differ in 16 of 64 episodes; shop draw sequences differ in 16 of 64. Economies part first in a planning phase with no earlier changed fight (a move's spent turn) in 0 of 64 ; after a changed fight or elimination in 18 of 64
Pairings differ in 0 of 64 episodes; fights with a different outcome or HP change: 103 of 512 matched fights, in 56 of 64 episodes
Any seat's HP differs at the stop in 56 of 64 episodes; any seat's survival in 5 of 64
Coach at the 5-1 stop: alive 64 vs 64 of 64; HP total 2147 vs 2125; HP differs in 10 of 64 (4 higher, 6 lower with varied opponents); survival changed in 0; stop kinds {'baseline': {'coach_decision': 64}, 'varied': {'coach_decision': 64}}
Copy-accounting errors: 0

seed     behaviours (seats 1-7)                         moved   boards  actions shops  pairings fights  coach HP
970000  FCSFFSC  [1, 2, 5, 7]                         4       7       0      0        0      2   40 -> 40
970001  SFCSSSS  [2, 3]                               3       4       0      0        0      1   26 -> 26
970002  FFSCCCF  [1, 2, 4, 5, 6]                      6      10       0      0        0      1   26 -> 26
970003  SFFFSCS  [2, 6]                               2       4       0      0        0      1   40 -> 40
970004  FFCSCSS  [1, 2, 3, 5]                         4       8       0      0        0      2   12 -> 15
970005  SSSSFCC  [5, 6, 7]                            4       5       0      0        0      0   40 -> 40
970006  FFCCFFS  [1, 2, 3, 4, 5]                      7      10       0      0        0      3   28 -> 26
970007  CSCSFFF  [1, 3, 5]                            4       6       0      0        0      1   40 -> 40
970008  CFFCCSS  [1, 2, 4, 5]                         6       8       1      1        0      1   27 -> 27
970009  CFSFCFC  [1, 2, 5, 7]                         5       7       0      0        0      0   27 -> 27
970010  CCFSSSS  [1, 2, 3]                            3       6       0      0        0      2   40 -> 40
970011  FFCSSSC  [1, 2, 3, 7]                         4       7       0      0        0      1   40 -> 40
970012  CCFSCFS  [1, 2, 5]                            3       6       0      0        0      0   29 -> 29
970013  CFSFCFC  [1, 2, 5, 7]                         4       7       0      0        0      2   40 -> 40
970014  SSFFFFF  [5]                                  2       2       0      0        0      0   40 -> 40
970015  CSCSCFF  [1, 3, 5]                            3       6       0      0        0      1   27 -> 27
970016  FSSCCSF  [1, 4, 5]                            3       6       1      3        0      3   28 -> 29
970017  SSSFFFS  [5]                                  3       2       2      3        0      1   40 -> 40
970018  CCFSCFF  [1, 2, 3, 5]                         5       8       0      0        0      2   31 -> 29
970019  CFCSCCF  [1, 2, 3, 5, 6]                      5      10       1      2        0      1   26 -> 26
970020  SSSFFFF  [5]                                  2       2       0      0        0      0   40 -> 40
970021  FSFCCCC  [1, 3, 4, 5, 6, 7]                   7       9       2      2        0      1   40 -> 40
970022  CSSFSSS  [1]                                  1       2       0      0        0      0   40 -> 40
970023  FSSFFFF  [1, 5]                               3       4       0      0        0      1   40 -> 40
970024  FSCFSFF  [1, 3]                               2       4       0      0        0      2   29 -> 40
970025  CFSFFFC  [1, 2, 5, 7]                         4       7       1      4        0      1   40 -> 40
970026  CCCSCCS  [1, 2, 3, 5, 6]                      5      10       0      0        0      2   14 -> 14
970027  FCSCCFC  [1, 2, 4, 5, 7]                      6       9       2      2        0      3   40 -> 40
970028  CCFFSCF  [1, 2, 3, 6]                         5       8       1      4        0      3   14 -> 14
970029  SCCFCSF  [2, 3, 5]                            3       6       0      0        0      1   25 -> 25
970030  SSSCFCF  [4, 5, 6]                            4       6       0      0        0      0   19 -> 19
970031  SCCCCSF  [2, 3, 4, 5]                         4       8       0      0        0      3   40 -> 40
970032  CCCCSSS  [1, 2, 3, 4]                         4       8       2      4        0      3   40 -> 29
970033  FFCFCFF  [1, 2, 3, 5]                         4       8       0      0        0      2   28 -> 28
970034  CCCFFSS  [1, 2, 3, 5]                         5       8       1      1        0      2   40 -> 29
970035  SFSSSSF  [2]                                  1       2       0      0        0      0   40 -> 40
970036  FSSFCFC  [1, 5, 7]                            3       5       0      0        0      1   29 -> 26
970037  SFSFFSC  [2, 5, 7]                            3       5       0      0        0      1   40 -> 40
970038  CFFSFFC  [1, 2, 3, 5, 7]                      5       7       0      0        0      3   40 -> 40
970039  CFFCFCC  [1, 2, 3, 4, 5, 6, 7]               10      11       0      0        0      3   30 -> 30
970040  SSFCFSF  [3, 4, 5]                            6       6       0      0        0      2   40 -> 40
970041  CFCFFFS  [1, 2, 3, 5]                         4       8       2      2        0      2   40 -> 40
970042  CFCFFFS  [1, 2, 3, 5]                         5       8       0      0        0      2   40 -> 40
970043  CFCFSSC  [1, 2, 3, 7]                         4       7       1      1        0      1   28 -> 28
970044  CFSFSFC  [1, 2, 7]                            3       5       0      0        0      1   25 -> 25
970045  CCCFCCC  [1, 2, 3, 5, 6, 7]                   6      11       0      0        0      3   26 -> 26
970046  SCSCSCF  [2, 4, 6]                            4       6       1      1        0      1   40 -> 40
970047  CCCCFSC  [1, 2, 3, 4, 5, 7]                   8      11       0      0        0      3   26 -> 26
970048  FCCCSSC  [1, 2, 3, 4, 7]                      6       9       0      0        0      1   25 -> 25
970049  CFFFSFC  [1, 2, 3, 7]                         4       7       0      0        0      2   40 -> 40
970050  CCCSCSF  [1, 2, 3, 5]                         4       8       0      0        0      2   40 -> 40
970051  FSSFSSC  [1, 7]                               2       3       0      0        0      1   29 -> 29
970052  FCSCSSS  [1, 2, 4]                            3       6       0      0        0      1   28 -> 28
970053  FFFFSCF  [1, 2, 6]                            4       6       0      0        0      3   40 -> 40
970054  CSCSSCC  [1, 3, 6, 7]                         4       7       0      0        0      1   40 -> 40
970055  CFCCFCF  [1, 2, 3, 4, 5, 6]                   6      12       0      0        0      2   40 -> 40
970056  CSFCCCC  [1, 4, 5, 6, 7]                      5       9       1      1        0      4   40 -> 31
970057  FFSSFFC  [1, 2, 5, 7]                         4       7       2      1        0      3   40 -> 40
970058  CSSSCSS  [1, 5]                               2       4       0      0        0      1   40 -> 40
970059  SCFFSCC  [2, 6, 7]                            3       5       0      0        0      2   40 -> 40
970060  FCFFSFC  [1, 2, 3, 7]                         6       7       0      0        0      1   40 -> 40
970061  CCCSSCF  [1, 2, 3, 6]                         4       8       1      1        0      2   30 -> 30
970062  FSFCSCC  [1, 3, 4, 6, 7]                      8       9       0      0        0      2   27 -> 27
970063  FSCFFCF  [1, 3, 5, 6]                         5       8       0      0        0      3   28 -> 29
(behaviours: S stay, C carry_corner, F front_spread; columns count changed seats, stages or fights)
```
