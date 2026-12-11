# Prompt cookbook

Ready-to-use English prompts by category. Each entry lists recommended
parameters. Defaults unless noted: `steps=100`, `cfg=4.0`, `sigma=5.0`,
`max-inference-seconds=30`, `negative=""`.

Use `-o out.wav` to choose the path; otherwise the WAV is written to the current
directory. A machine-readable version of this library is in `prompts.jsonl`.

## Nature and weather

**Steady rain on a tin roof**
```
Steady rain pattering on a tin roof at night, close perspective, no thunder.
```
`seconds=20 steps=100 cfg=4.0 negative="music, speech"`

**Heavy rain with distant thunder**
```
Heavy rain hitting a window with distant rolling thunder, indoor perspective.
```
`seconds=25 steps=100 cfg=4.0 negative="music, speech"`

**Forest wind**
```
Strong wind blowing through tall trees, leaves rustling, a few distant birds.
```
`seconds=20 steps=100 cfg=4.0`

**Campfire**
```
A campfire crackling with occasional pops and soft wind, close perspective.
```
`seconds=15 steps=100 cfg=4.0`

**Ocean waves**
```
Ocean waves gently crashing on a sandy beach, rhythmic, wide outdoor space.
```
`seconds=25 steps=100 cfg=4.0`

**Snow footsteps**
```
Footsteps walking slowly on fresh snow, crunchy and quiet, cold open space.
```
`seconds=8 steps=100 cfg=4.0`

**Water pouring into a glass**
```
Pouring water into a glass, clear liquid flowing, pitch rising as the glass fills.
```
`seconds=6 steps=100 cfg=4.0`

**Boiling water**
```
Water boiling in a metal pot, steady bubbling and steam, kitchen ambience.
```
`seconds=15 steps=100 cfg=4.0`

**Stream**
```
A small forest stream flowing over rocks, clear water, gentle continuous motion.
```
`seconds=20 steps=100 cfg=4.0`

## Urban and human environments

**City traffic**
```
Busy city traffic, cars passing, horns in the distance, street-level perspective.
```
`seconds=20 steps=100 cfg=4.0`

**Subway train arriving**
```
A subway train arriving at a platform, screeching brakes, metallic rumble, tunnel reverb.
```
`seconds=12 steps=100 cfg=4.0`

**Construction site**
```
A construction site with an electric drill and distant hammering, outdoor city ambience.
```
`seconds=15 steps=100 cfg=4.0`

**Crowd**
```
A large crowd murmuring in a stadium concourse, footsteps and distant announcements.
```
`seconds=20 steps=100 cfg=4.0 negative="speech"`

**Door slamming**
```
A heavy wooden door slamming shut in a stone hallway, sharp impact with a long reverb tail.
```
`seconds=3 steps=100 cfg=4.0`

**Elevator**
```
An old elevator door opening with a metallic rumble and a soft chime, small cabin.
```
`seconds=6 steps=100 cfg=4.0`

**Siren passing**
```
A police siren passing by on a wet city street, Doppler effect, distant traffic.
```
`seconds=10 steps=100 cfg=4.0`

**Rain on a car roof**
```
Rain drumming on a car roof from inside the cabin, muffled and close.
```
`seconds=20 steps=100 cfg=4.0`

## Animals and creatures

**Chicken**
```
A chicken clucking and cackling loudly in a barnyard, close perspective.
```
`seconds=10 steps=100 cfg=4.0`

**Rooster**
```
A rooster crowing at dawn in a farmyard, clear and distant.
```
`seconds=5 steps=100 cfg=4.0`

**Dog barking**
```
A large dog barking loudly in a park, close-up, outdoors with light ambience.
```
`seconds=10 steps=100 cfg=4.0`

**Cat meowing**
```
A cat meowing softly indoors, close perspective, quiet room tone.
```
`seconds=4 steps=100 cfg=4.0`

**Horse galloping**
```
A horse galloping on a dirt road, hooves hitting packed earth, rhythmic, outdoor ambience.
```
`seconds=8 steps=100 cfg=4.0`

**Birds at dawn**
```
Birds chirping at dawn in a forest, many species, gentle and distant.
```
`seconds=20 steps=100 cfg=4.0`

**Crickets at night**
```
Crickets chirping on a warm summer night, steady and wide.
```
`seconds=20 steps=100 cfg=4.0`

**Wolf howl**
```
A distant wolf howling in a cold mountain valley, long reverb, night ambience.
```
`seconds=8 steps=100 cfg=4.0`

**Insects buzzing**
```
A swarm of insects buzzing around a lamp at night, close and restless.
```
`seconds=12 steps=100 cfg=4.0`

## Human actions and foley

**Mechanical keyboard**
```
The crisp, rhythmic click-clack of fast typing on a mechanical keyboard, close perspective.
```
`seconds=8 steps=100 cfg=4.0`

**Mouse click**
```
A single mouse click, sharp plastic click, close-up, quiet room.
```
`seconds=2 steps=100 cfg=4.0`

**Footsteps on concrete**
```
Footsteps walking on a concrete sidewalk, steady pace, outdoor city ambience.
```
`seconds=8 steps=100 cfg=4.0`

**Footsteps on wood**
```
Barefoot footsteps on a wooden floor, creaking boards, indoor room.
```
`seconds=8 steps=100 cfg=4.0`

**Brushing teeth**
```
Brushing teeth, toothbrush bristles scrubbing, bathroom acoustics, close perspective.
```
`seconds=8 steps=100 cfg=4.0`

**Pouring coffee**
```
Coffee pouring into a ceramic mug, liquid stream, gentle gurgle, kitchen.
```
`seconds=5 steps=100 cfg=4.0`

**Cooking in a pan**
```
Food sizzling in a hot frying pan, oil popping, kitchen ambience.
```
`seconds=10 steps=100 cfg=4.0`

**Electric drill**
```
An electric drill running and stopping, workshop ambience, close perspective.
```
`seconds=8 steps=100 cfg=4.0`

**Vacuum cleaner**
```
A vacuum cleaner running on a carpet, motor hum, indoor room.
```
`seconds=10 steps=100 cfg=4.0`

**Hair dryer**
```
A hair dryer running, steady air blast and motor whine, bathroom.
```
`seconds=10 steps=100 cfg=4.0`

## Impacts, transitions and UI

**Glass shattering**
```
A single wine glass shattering on a tile floor, sharp transient with scattered debris.
```
`seconds=3 steps=100 cfg=4.0`

**Metal impact**
```
A heavy metal pipe hitting concrete, loud clang with metallic ring and short reverb.
```
`seconds=3 steps=100 cfg=4.0`

**Wood breaking**
```
A wooden plank cracking and breaking, dry snap, close perspective.
```
`seconds=3 steps=100 cfg=4.0`

**Whoosh transition**
```
A fast cinematic whoosh transition, air rushing past, short and punchy.
```
`seconds=2 steps=100 cfg=4.0`

**UI click**
```
A clean digital UI click, short and bright, close perspective.
```
`seconds=1 steps=100 cfg=4.0`

**Notification**
```
A soft smartphone notification chime, two-note tone, quiet room.
```
`seconds=2 steps=100 cfg=4.0`

**Doorbell**
```
A classic doorbell ringing twice, indoor hallway.
```
`seconds=4 steps=100 cfg=4.0`

**Explosion**
```
A deep cinematic explosion with a sharp initial crack and long rumbling tail.
```
`seconds=5 steps=100 cfg=4.0 negative="music"`

## Ambience and room tone

**Office room tone**
```
Quiet office room tone, faint computer fans, distant keyboard typing, air conditioning hum.
```
`seconds=25 steps=100 cfg=4.0 negative="music, speech"`

**Cafe**
```
A cozy cafe interior, quiet conversation murmur, cups clinking, espresso machine hiss.
```
`seconds=25 steps=100 cfg=4.0 negative="music"`

**Forest night**
```
A calm forest at night, light wind, distant owls and insects, wide stereo-like depth.
```
`seconds=30 steps=100 cfg=4.0`

**Beach**
```
A quiet beach with gentle waves, light wind and distant seagulls, open air.
```
`seconds=30 steps=100 cfg=4.0`

**Rainy street at night**
```
A rainy city street at night, wet asphalt, passing cars, neon ambience.
```
`seconds=30 steps=100 cfg=4.0 negative="music, speech"`

**Server room**
```
A server room with steady fan noise and occasional disk activity, cold and enclosed.
```
`seconds=20 steps=100 cfg=4.0`

## Technology and sci-fi

**Spaceship engine**
```
A deep sci-fi spaceship engine hum with subtle mechanical pulses, enclosed cockpit.
```
`seconds=15 steps=100 cfg=4.0`

**Laser blast**
```
A sharp sci-fi laser blast, bright zap with a short decaying tail.
```
`seconds=2 steps=100 cfg=4.0`

**Portal**
```
A swirling magical portal opening, layered shimmering energy and low rumble.
```
`seconds=6 steps=100 cfg=4.0`

**Robot servo**
```
A small robot servo motor moving, precise mechanical whirs and clicks, close perspective.
```
`seconds=5 steps=100 cfg=4.0`

**Hologram glitch**
```
A hologram glitching with digital stutters, electric crackle and brief dropouts.
```
`seconds=4 steps=100 cfg=4.0`

## Music-like and percussive

**Drum hit**
```
A single deep kick drum hit, punchy and tight, close perspective.
```
`seconds=2 steps=100 cfg=4.0`

**Cymbal crash**
```
A bright cymbal crash with a long shimmering decay, close perspective.
```
`seconds=4 steps=100 cfg=4.0`

**Bass drop**
```
A deep cinematic bass drop, sub-heavy impact with a short tail.
```
`seconds=3 steps=100 cfg=4.0`

**Riser**
```
A rising synth riser building tension, smooth pitch sweep, cinematic.
```
`seconds=5 steps=100 cfg=4.0`

**Sparkle**
```
A magical sparkle sound, bright bell-like shimmer with tiny scattered particles.
```
`seconds=3 steps=100 cfg=4.0`

## Horror and fantasy

**Monster growl**
```
A deep monstrous growl in a dark cave, wet and guttural, close perspective.
```
`seconds=6 steps=100 cfg=4.0`

**Creaking door**
```
An old wooden door creaking open slowly, long hinge squeak, empty house reverb.
```
`seconds=6 steps=100 cfg=4.0`

**Ominous drone**
```
A low ominous drone with occasional metallic creaks, dark concrete tunnel.
```
`seconds=20 steps=100 cfg=4.0`

**Ghostly whisper**
```
A faint ghostly whisper in an empty hallway, breathy and distant, heavy reverb.
```
`seconds=6 steps=100 cfg=4.0 negative="music"`

**Magic spell**
```
A magical spell being cast, shimmering energy burst with a bright rising sparkle.
```
`seconds=4 steps=100 cfg=4.0`

## Tips for using this cookbook

- Replace one or two details to fit your scene; keep the structure.
- Generate 3–5 seeds per prompt and keep the best.
- If the result is noisy, check the language and add
  `--negative-prompt "music, speech, hiss"`.
- For layered scenes, generate each entry separately and mix outside the model.
