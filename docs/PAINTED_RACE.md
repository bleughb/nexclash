# A painted race in Layer 2: notes for the next one

From Enduro Racer 1.1 to 1.4 (`games/enduro_racer.md` has the details). For a road game that composes a picture in a buffer and copies it a few times a second.

**What shows what.** Layer 2 has the whole race view, in two pictures of which one is on show: the sky, the ground with the road, then the things from far to near.
Sprites have only what must not move with the view: the panel and texts over it. The ULA goes on below with the game's own picture, which nobody sees; it is the proof that nothing
of the game has changed. The sky lies unturned and is turned by the scroll register from the Copper. All places come from the values the game itself works out, never from its dots.

**The free time.** One update of the game is 120 to 175 ms. Its own step takes about 18 ms of that at 28 MHz, its copy another part. In a painted picture the ground with the road
takes 3.8 to 5.1 ms, made in one pass, and looking up which picture 0.2 to 1.2 ms; the things take the rest. In the heaviest place of each stage the first beat of 40 ms had 3.0 to 9.7 ms
to spare. That is enough for a picture every two frames (23 to 24 a second), not for one a frame.

**What I would do differently.**
1. Work out the step ahead and note what it draws from the first day. A painted race built first and smoothed afterwards means two sets of hooks.
2. Look for every place the game reads its keys before promising how fast it answers. Here there are two readings, 60 ms apart, and the first plan knew only one.
3. Make a second model of the picture, apart from the hooks, before the hooks: the last five faults of 1.4 were found by comparing with it, not by looking.
4. Give each thing one series of sizes, about 7 % apart, from one large painting. Sets painted size by size change their colours as they come nearer.
5. The DMA's second dimension saves most of the time for things. It needs core 3.03: ask for the core once at the start and leave the option without effect before that.
6. Look at the clock at least once a frame in every long piece of work, and take the interrupt's own long work out of what is counted as the step's.
7. Say how each jump is known (a new stage, a crash, a new owner of a depth) before moving anything in between, and plant a fault for each.
8. A noise made by the processor stops all drawing. Find those places first: they are the gaps the player will still see.
