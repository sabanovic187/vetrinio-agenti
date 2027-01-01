"""Zaliha gotovih jezivih priča (ručno napisane, sa slikom za svaki kadar). Server ih troši redom, bez AI pisca.

tema | naslov videa | man ili woman (ko priča; po tome se bira glas)
look: kako izgledaju ljudi i mjesto (dodaje se svakoj slici)
@pokret [efekti] | opis slike        -> kadar koji počinje sa sljedećom rečenicom
^riječ pokret [efekti] | opis slike  -> rez usred prethodne rečenice, na toj riječi
Rečenica /                            -> " /" na kraju = duža pauza
Prva rečenica je pitanje na kartici."""
from __future__ import annotations

import re

MOVES = ("push", "pull", "left", "right", "up", "down", "hold", "crash", "shake")
FX = ("knock", "creak", "heartbeat", "buzz", "ding", "static", "sting", "swell", "breath", "steps", "thud", "whoosh", "door", "click")
LIGHTS = ("flicker", "glitch")

TEXT = """
someone singing on the baby monitor | She Was Singing to Our Baby. My Wife Was at the Store. | man
look: The father is a man in his thirties with short brown hair, a beard and a grey t-shirt. The house is a cozy suburban home at night. The baby monitor is a small white handheld device with a round speaker and a little screen glowing green.
@push static glitch | Close-up of a white baby monitor glowing green on a dark kitchen counter, a steaming mug beside it
What did you hear on the baby monitor that made you run? /
@right | The father making coffee in a dim kitchen at night, the baby monitor glowing on the counter next to him, warm lamp light
I was in the kitchen when I heard my wife on the baby monitor.
@push | Close-up of the father smiling tenderly while holding the baby monitor near his ear
She was singing our son to sleep.
She can't sing at all. So I smiled, and I turned it up. /
@crash door | The front door of the house wide open at night, a young woman with long blond hair and a yellow raincoat standing there smiling with two full grocery bags
Then the front door opened.
And my wife walked in, with the groceries. /
@push hush | Extreme close-up of the father's face turning pale, eyes wide, green light from the monitor on his cheek
The singing didn't stop. /
@up steps | The father running up a dark wooden staircase, seen from below, long shadow on the wall
I ran upstairs so fast that I fell twice.
@pull creak | A quiet nursery at night seen from the doorway, a wooden crib under a moonlit window, a star mobile, nobody else in the room
But the nursery was empty.
@push | A baby sleeping peacefully in a wooden crib, soft moonlight, seen from above
Just my son, fast asleep.
@left | The father leaning over the crib with a relieved smile, one hand on the rail, the baby monitor in his other hand
I told myself it was the radio. Some other family, some other baby. /
@push heartbeat | Over the father's shoulder, his hand holding the baby monitor up in front of the crib, the little screen glowing green
Then I looked at the monitor in my hand.
On the little screen, I could see the crib. And I could see me. /
@crash sting glitch | Close-up of the baby monitor screen in a hand, green night vision image on it, a man leaning over a crib and a tall thin woman with long black hair standing right behind him
And I could see her, standing right behind me. /
@push hush breath | Green night vision close-up of a pale woman with long black hair over her face, holding one thin finger to her lips
She put one finger to her lips.

the husband at the door | My Husband Was at the Door. He Was Also in Bed. | woman
look: The husband is a man in his thirties with messy black hair and blue striped pajamas. The wife has shoulder-length red hair and a white nightshirt. Suburban house at night.
@push buzz | A phone glowing on a nightstand in a dark bedroom, beside a small lamp
What did your doorbell camera show you at three in the morning? /
@push | The wife lying in bed in a dark bedroom, her face lit blue by the phone in her hand, her husband asleep behind her with his back to us
My phone woke me up. It said, somebody is at your front door.
@right glitch | Doorbell camera view with a fisheye look, an empty porch at night, a shadow at the edge of the picture
So I opened the camera.
@crash sting | Doorbell camera fisheye view of the husband in blue striped pajamas standing barefoot on the porch at night, scared, looking up into the camera
It was my husband. Barefoot. In his pajamas. /
@pull | The wife in bed smiling with relief at the phone, the other half of the bed in deep shadow
He sleepwalks sometimes. So I almost laughed. /
@push hush | The wife slowly turning her head in bed, eyes wide, next to her a big sleeping shape under the blanket seen from behind
But then I felt the bed move.
@push breath | Back of a man's head with messy black hair on a pillow in the dark, blanket pulled up high, very still
My husband was right next to me. Asleep. Breathing. /
@crash knock | Close-up of a bare fist knocking on a dark wooden front door at night
On the camera, he knocked again. Very quietly.
@push glitch | Doorbell camera fisheye close-up of the husband's face, crying, whispering, one hand on the door
Then he leaned in, and he whispered. /
Honey, please. Open the door.
@shake heartbeat | Close-up of the wife's terrified eyes lit blue by the phone, her hand over her mouth
That's not me in the bed. /
@push hush | The dark bedroom seen from above, the wife frozen stiff on one side of the bed, the big shape under the blanket on the other side
And next to me, the breathing stopped. /
@crash sting | A man's shape sitting up in bed in the dark, only a silhouette with two small pale shining eyes, messy hair, looking straight at us
And something said, in my husband's voice. /
Who are you talking to?

the blanket for room twelve | The Empty Room That Called Every Night | woman
look: The receptionist is a young woman with a dark ponytail, round glasses and a green hotel vest. A small old hotel with brown wooden walls, red carpet and yellow lamps. The old man is very thin with a white beard and a grey cardigan.
@push buzz | An old red telephone on a wooden hotel reception desk at night, a single yellow lamp
What happened on your night shift that made you quit? /
@right | The receptionist alone behind the wooden desk of a small empty hotel lobby at night, yellow lamp, red carpet
I worked nights at a small hotel.
@push buzz | The receptionist holding an old red telephone to her ear, looking puzzled
Every night, at two, room twelve called the desk.
@push | An old man with a white beard sitting on the edge of a bed in a dark hotel room, holding a telephone, shivering, breath visible
It was an old man. Always polite. He said, it's so cold in here. Could I have a blanket? /
@crash thud | A hotel room door at the end of a dark corridor, covered in dust and spider webs, a heavy padlock on it
But nobody was staying in room twelve. It had been locked for years. /
@pull | A folded red blanket lying on the carpet in front of an old dusty door in a dim hotel corridor
So one night, I left a blanket outside the door.
@left | The receptionist smiling and drinking tea at the desk next to the silent red telephone
And the calls stopped. I was so happy. /
@push glitch | The receptionist leaning close to a small old security monitor, blue light on her glasses
Then I checked the cameras, to see who took it.
@push creak glitch | Grainy security camera view from above of a dark hotel corridor, a dusty door slowly opening from the inside, darkness behind it
The door opened from the inside.
@right steps glitch | Grainy security camera view from above, the thin old man with a white beard walking down the corridor with a red blanket over his shoulders
He picked up the blanket, and he walked down to the lobby. /
@crash sting glitch | Grainy security camera view from above of the hotel lobby, the receptionist sitting at the desk, the thin old man standing in the dark corner right behind her chair
And he stood behind my chair. All night.
@pull glitch hush | Security camera view from above of the same lobby, the receptionist reading a book, the old man closer, leaning over her shoulder
Every night since. /
@push | The receptionist asleep with her head on the desk, lamp light, a dark shape of a person behind her
Last night, I fell asleep at my desk. It was freezing. /
@crash sting | The receptionist waking up at the desk, eyes wide with fear, a red blanket wrapped around her shoulders
When I woke up, I had a blanket on my shoulders.

the extra plate at grandma's table | Grandma Always Set One Extra Plate | man
look: The narrator is a young man with curly brown hair and a dark green sweater. The little girl is six, with two blond braids and a red dress. An old country house dining room with a long wooden table, candles and flowered wallpaper.
@push | An old dining table with candles and plates at night, one empty wooden chair in the middle, flowered wallpaper
What family rule did you understand too late? /
@right | A kind old woman with white hair in a bun setting plates on a long wooden table by candle light
My grandma always set one extra plate at dinner.
@push | Close-up of a clean white plate, a fork and a glass in front of an empty wooden chair, candle light
Nobody ever sat there.
@push | Close-up of the old woman with white hair looking very serious, one finger raised, candle light from below
And she had one rule. Never take away his chair. /
@pull | The long dining table seen from the end, a family of five adults in dark clothes eating quietly, grandma's place empty with a candle
Last winter, she passed away. So we had dinner at her house, just us.
@left thud | The young man with curly hair carrying an old wooden chair out of the dining room
There wasn't much space. So I took the extra chair to the garage. /
@push | The little girl with blond braids staring across the table, not eating, big worried eyes, candle light
Halfway through dinner, my niece stopped eating. She was staring at me.
@right | The young man leaning over the table and smiling kindly at the little girl
I asked her what was wrong. /
@push hush | Close-up of the little girl with blond braids whispering, pointing with one small finger straight at us
She whispered, he's angry. You took his chair.
@crash heartbeat | The young man's face frozen, smile gone, candle flame flickering, darkness behind him
Everybody stopped eating. /
@push | The family around the table turning their heads, all staring at the same spot, candles burning low
I said, so where is he sitting now? /
@crash sting flicker | The young man sitting at the table seen from the front, a huge dark human shadow shape sitting on his lap with long arms around him, candles nearly out
And she said, on you. /
@push hush breath | Close-up of two long grey shadow hands resting on the young man's shoulders, his terrified eyes looking sideways
And then I understood why my legs had gone numb.

the elevator full of people | The Elevator Was Full. Nobody Was Breathing. | woman
look: The narrator is a woman in her twenties with short black hair, a blue coat and a brown shoulder bag. An old apartment building with green walls. The people in the elevator wear old grey coats and always face the back wall.
@push ding | Closed old metal elevator doors in a dim green hallway at night, a round button glowing orange
What did you see in the elevator that made you take the stairs? /
@right | The woman with short black hair waiting alone in front of an elevator in an old green apartment lobby at night
I came home late, and I called the elevator.
@crash ding | Open elevator doors, a crowded old elevator with eight people in grey coats, all standing with their backs to us, facing the back wall
It was full. Eight people. All of them facing the wall.
@push | The woman standing in front of the elevator with a polite nervous smile
Nobody turned around. So I said, it's fine, I'll take the next one. /
@push ding | Elevator doors opening, yellow light spilling into the green hallway onto the woman
The doors closed. And they opened again. /
@crash sting | The same eight people in grey coats with their backs to us in the elevator, with one narrow empty gap in the middle, the size of one person
Same eight people. But now there was a space in the middle. Just big enough for me. /
@up steps | The woman running up a dark concrete staircase, coat flying, seen from below
I took the stairs.
@right ding | View through a staircase door into a hallway, an open glowing elevator, grey coats visible inside
Second floor. Ding. The elevator was there. The doors were open.
@push ding flicker | Hallway with an open elevator, the eight people in grey coats now turned half sideways, faces still hidden in shadow
Third floor. Ding. They had started to turn around. /
@shake heartbeat | The woman's hand shaking with keys at the lock of an apartment door, close-up
I ran to my apartment, and I locked the door. I locked it twice.
@pull hush | The woman sitting on the floor with her back against her apartment door, eyes closed, relieved, dark apartment
It was quiet. I was safe. /
@push ding | The dark hallway inside the apartment, a wardrobe with closed doors, thin yellow light shining through the gap between the doors
And then I heard it. Ding. /
@crash sting | Open wardrobe doors in a dark bedroom, bright yellow elevator light inside, eight people in grey coats standing in it facing us, their faces completely in shadow, one empty gap in the middle
It came from my bedroom closet.

dad's last voicemail | My Dad's Last Voicemail Changed | woman
look: The narrator is a woman in her thirties with long brown hair, a mustard yellow sweater and jeans. A small house in the evening with warm lamps and dark windows.
@push buzz | A phone lying on a kitchen table in the evening, its screen glowing softly, an empty cup beside it
What was the last voicemail your dad ever left you? /
@right | The woman with long brown hair sitting at a kitchen table in the evening, holding her phone to her ear, sad smile
My dad passed away two years ago. But I kept his last voicemail.
@push | A framed photo of a friendly older man with grey hair, glasses and a checkered shirt on a shelf, warm lamp light
Hi honey, it's Dad. Call me when you get home. /
@pull | The woman curled up on a sofa with the phone at her ear, rain on the window behind her
I play it every Sunday. I know every word.
@left click | The woman in her dark hallway at the front door, taking off her coat, one lamp on
Last Sunday, I came home, I locked the door, and I played it. /
@push hush static | Extreme close-up of a phone against the woman's ear, long brown hair, her eyes suddenly wide
Hi honey, it's Dad.
Don't go home tonight. /
@push heartbeat | The woman standing completely still in her kitchen, phone in hand, dark doorway behind her
I played it again. Same voice. But this time, it kept going.
@push | Close-up of the woman's hand over her mouth, tears in her eyes, phone light on her face
He sounded so scared. He said, he's already inside. /
@up creak | A dark wooden staircase seen from below, a thin line of light under a door at the top
And then, upstairs, a floorboard moved.
@shake breath | The woman backing away against the kitchen wall, phone pressed to her chest, looking up at the ceiling
I didn't move. I didn't breathe. /
@push hush steps | The top of the dark staircase, two old brown shoes standing at the edge of the light, everything above the knees in darkness
And from the top of the stairs, I heard my dad's voice. /
@crash sting | A tall dark figure of an older man at the top of the staircase, glasses reflecting light, a smile that is too wide, one hand on the railing
Hi honey. You're home.

photos taken while I slept | Somebody Was Taking Photos of Me Sleeping | woman
look: The narrator is a young woman with a blond bob haircut and a light purple pajama top. A small bedroom with a white bed, a wooden door and blue moonlight.
@push buzz | A phone on a white pillow in a dark bedroom, its screen glowing
What did you find on your phone that you never took? /
@right | The young woman with a blond bob sitting up in bed in the morning light, looking at her phone, confused
I live alone. One morning, there was a new photo on my phone.
@crash sting | A photo-like view from the foot of a bed at night, the young woman asleep under a white blanket in blue moonlight
It was me, asleep. Taken from the end of my bed. /
@push click | Close-up of hands fastening a big new metal lock on a wooden door
So I changed the locks.
@crash click | A view from right beside a bed at night, looking down at the sleeping young woman, blue moonlight
The next morning, there was another one. Taken from right next to me. /
@left thud | A heavy chair wedged under the handle of a closed bedroom door at night, the young woman stepping back from it
I put a chair against the door.
@crash click | Extreme close-up of the sleeping young woman's closed eye and cheek in blue light
The third photo was just my eye. /
@push heartbeat | The young woman lying awake in bed in the dark, eyes wide open, clutching her phone to her chest with both hands
So the fourth night, I didn't sleep. I held the phone in my hand until the sun came up. /
@pull | The young woman crying with relief on her bed in warm morning light, phone in her hand
And there was no new photo. I actually cried. /
@push hush | Close-up of a thumb over a phone screen that shows a tiny dark bedroom picture
Then I saw that there was a video. Eight hours long.
@push glitch static | A view straight down from the ceiling at night, the young woman lying in bed far below, awake, holding a glowing phone to her chest
It was me, lying there, holding my phone.
@up | The young woman sitting on her bed slowly lifting her eyes upward, fear on her face, morning light
And it was filmed from the ceiling. /
@crash sting | View from a bed looking straight up at a dark bedroom ceiling, a pale thin person with long limbs pressed flat against the ceiling, holding a small glowing light, face hidden in shadow
So I looked up.

the man in my daughter's drawings | My Daughter Kept Drawing the Same Man | woman
look: The mother has dark brown hair in a loose bun and a grey cardigan. The daughter is five, with black curly hair and yellow pajamas. The children's drawings are simple crayon drawings on white paper.
@push | A child's crayon drawing on white paper of a small house and a happy family of stick figures, crayons around it, lamp light
What did your child draw that made you lock the doors? /
@right | The little girl with black curly hair drawing with crayons at a kitchen table, her mother smiling behind her
My daughter loves to draw our family.
@push | A child's crayon drawing of a mother, a father and a little girl holding hands, and far behind them a very tall black stick man without a face next to a tree
Me, her dad, her. And a very tall man, out by the tree. /
@push | Close-up of the little girl with black curly hair looking up calmly, a black crayon in her hand
I asked who he was. She said, he's only tall at night. /
@crash thud | A child's crayon drawing of a house at night with a very tall black stick man without a face standing right at the window
On Tuesday, he was at the window.
@crash thud | A child's crayon drawing of the inside of a house, a very tall black stick man without a face bending on the staircase
On Wednesday, he was on the stairs. /
@left click | The mother locking a front door at night, looking over her shoulder, worried
I checked every door. I checked every window. I didn't sleep. /
@push | A child's crayon drawing of a big bed with a mother and a father sleeping under a long blue blanket, nobody else in the room
On Thursday, she drew our bedroom. Just me and her dad, in bed.
@pull | The mother hugging her little daughter tightly, smiling with closed eyes, relieved
No tall man. I hugged her so hard. /
@push hush | Close-up of the little girl over her mother's shoulder, not smiling, looking straight at us
I said, so he's gone? And she shook her head. /
@push | The little girl's small finger pointing at the bottom of a crayon drawing of a bed
She said, Mommy. Count the feet. /
@crash sting heartbeat | Close-up of a child's crayon drawing, the end of a big bed with a blue blanket, and six bare feet sticking out from under it in a row, the two in the middle long and black
Six.

footprints in the snow | There Were Footprints to My Cabin. None Going Back. | man
look: The narrator is a man in his forties with a red beard, a black wool hat and a green winter jacket. His brother is a big man with a brown beard and an orange jacket. A small wooden cabin in a snowy pine forest.
@push | A single line of footprints in fresh snow leading from a dark pine forest to a small wooden cabin with one lit window, early blue morning
What did you find in the snow that made you leave? /
@right | The man with a red beard drinking coffee on the porch of a small snowy cabin, pine forest all around
I was alone in a cabin, a full day from the nearest town.
@crash sting | View from a cabin porch of one line of deep footprints crossing the white snow from the dark forest right up to the door
One morning, there were footprints in the snow. From the trees to my door. /
@push | Close-up of deep boot prints in the snow ending at a wooden doorstep
And none going back. /
@shake heartbeat | The man with a red beard opening a cupboard in a dark cabin with a flashlight, tense
So he was inside. I searched everything. Under the bed. In the attic.
@pull | The man sitting alone on a wooden chair in the cabin, flashlight in his lap, confused, empty room
Nobody. /
@left | The big brother in an orange jacket arriving at the cabin on a snowmobile, snow flying
I called my brother, and he drove up.
@push hush | The big brother kneeling in the snow, touching a footprint with his glove, his face serious
He looked at the footprints for a long time. /
Then he said, nobody walked in.
@push | Extreme close-up of a boot print in the snow, the heel side pressed very deep
Look at the heels. Somebody walked out. Backwards. /
@crash swell | The man with a red beard turning pale, breath visible in the cold air, looking back at the cabin
So he had been in there with me. The whole week. /
@pull | The two men driving away on a snowmobile through the forest at dusk, the small cabin far behind them
We left right away. I've been home for three days now. /
@push hush | A quiet suburban house at night in falling snow, one warm lit window, clean white snow in the garden
Last night, it snowed here too. /
@crash sting | A line of footprints in fresh snow crossing a suburban garden from the dark street and ending right at a front door with a welcome mat, warm light from the house
And this time, they go in.

the cat that came back | Our Cat Came Home. Then the Vet Called. | man
look: The narrator is a man in his thirties with glasses, short black hair and a brown sweater. The cat is a big orange cat with one torn ear and a blue collar. A cozy small house in the evening.
@push | A big orange cat with a torn ear and a blue collar sitting on a doorstep at night, seen from behind, eyes hidden, light from the open door
When did you realize that it wasn't your pet? /
@right | The man with glasses putting a paper sheet on a street pole in the rain, looking sad, evening
Our cat disappeared in March. We looked for him for a month.
@push | The orange cat with a torn ear and a blue collar sitting at a glass door at night, the man running to open it, happy
Then one night, he was sitting at the door.
@push | Close-up of the orange cat with one torn ear and a blue collar in the man's arms, warm lamp light
Same torn ear. Same blue collar. I cried. /
@left | The orange cat sitting stiffly in front of a full food bowl in a dark kitchen, not touching it
He was a little different. He didn't eat.
@push | The orange cat sitting upright at the end of a bed at night, staring with wide round shining eyes at the sleeping man
He didn't sleep. He just watched us. /
But he had been out there for a month. So we didn't worry. /
@crash buzz | A ringing phone on a kitchen counter in the evening, the man's hand reaching for it
Then, yesterday, the vet called.
@push | The man with glasses on the phone in the kitchen, smiling politely
She said, good news. We found your cat! /
@push hush | A kind vet in a white coat holding a skinny orange cat with a torn ear and a blue collar in a bright animal clinic
He's been here with us since March. /
@shake heartbeat | Close-up of the man with glasses, smile gone, phone at his ear, slowly turning his head
I looked down the hall. /
@push | A long dark hallway in a house, at the far end a cat sitting upright in silhouette with two bright round eyes
He was sitting there, in the dark. He had heard everything. /
@crash sting | Close-up of the orange cat's face in the dark, with a wide human-like smile and round eyes looking straight at us
And he said, meow. /
@push hush breath | The dark hallway, the cat shape now standing upright on two long thin legs, head touching the ceiling, two bright round eyes
Not like a cat. Like a person, saying the word meow.
"""


def parse(text: str) -> list[dict]:
    out = []
    for block in re.split(r"\n\s*\n", text.strip()):
        rows = [r.strip() for r in block.splitlines() if r.strip()]
        topic, title, who = (x.strip() for x in rows[0].split("|"))
        e = {"topic": topic, "title": title, "narrator": who, "look": rows[1].split(":", 1)[1].strip(), "lines": [], "shots": []}
        for r in rows[2:]:
            if r[0] in "@^":
                head, prompt = (x.strip() for x in r[1:].split("|", 1))
                w = head.split()
                at = f"{len(e['lines']) - 1}.{w.pop(0)}" if r[0] == "^" else str(len(e["lines"]))
                e["shots"].append({"at": at, "move": w[0], "fx": w[1:], "prompt": prompt})
            else:
                long = r.endswith(" /")
                e["lines"].append({"say": r[:-2].strip() if long else r, "gap": .6 if long else .25})
        out.append(e)
    return out


READY = parse(TEXT)


def next_ready(recent: list[str]) -> dict | None:
    used = {str(t).lower() for t in recent}
    return next((e for e in READY if e["topic"].lower() not in used), None)


def by_title(text: str) -> dict | None:
    n = lambda x: "".join(ch for ch in str(x).lower() if ch.isalnum())
    return next((e for e in READY if n(text) in (n(e["topic"]), n(e["title"]))), None)
