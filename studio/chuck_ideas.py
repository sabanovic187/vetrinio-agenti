"""Zaliha gotovih, ručno napisanih scenarija. Server ih uzima redom kojim još nisu korišteni, a AI samo režira kadrove.
Format: tema | naslov, pa rečenice (jedan red = jedna rečenica u glasu). '/' na kraju reda = duža pauza (prije ili poslije fore).
Kad se zaliha potroši, AI piše nove po uzoru na ove."""
from .chuck_examples import HOLE, JUMP

TEXT = """
time stops for everyone except Chuck | What If Time Stopped for Everyone Except You?
What if time stopped for everyone except you?
Chuck goes first.
He has one plan. Free pizza.
The pizza guy is frozen. The street is frozen. Nobody can stop him.
But light is frozen too.
And if light can't reach your eyes, you can't see anything. /
So now it's completely dark, and Chuck has to feel his way to the pizza.
One step. Two steps. And he's stuck.
Because the air is frozen too. It won't move out of his way.
So there he is. One inch from the pizza. In the dark. /
Then time starts again.
And the dog eats the pizza. /
Would you still stop time?

waking up invisible | What If You Woke Up Invisible?
What if you woke up invisible?
Chuck goes first.
He's going to walk into the cinema without paying.
There's just one problem. /
Your eyes work by catching light.
But now, light goes straight through them.
So nobody can see Chuck. And Chuck can't see anybody. /
He says hello to a lamp post.
He says sorry to a tree.
And he forgot one more thing. His clothes are not invisible.
So the whole city is watching an empty hoodie talk to a tree. /
Only the dog isn't surprised. Chuck still smells like Chuck. /
Where would you go first?

friction disappears for an hour | What If Friction Disappeared for One Hour?
What if friction disappeared for one hour?
Chuck goes first.
He just wants to cross the street.
He takes one step, and his foot slides away.
Without friction, shoes can't grip the ground.
So Chuck is lying in the road, and he can't get up. /
Then he has an idea. He pushes the dog.
It works! Chuck starts to slide.
So does the dog. The other way. /
But without friction, nothing slows you down either.
Goodbye, street. Goodbye, city. Hello, beach.
To slow down, he has to throw something forward.
So Chuck throws his shoes. /
Now he's a little slower. And barefoot. /
What would you throw first?

jumping off the space station | What If You Jumped Off the Space Station?
What if you jumped off the space station?
Chuck goes first.
He thinks he'll fall straight home, just in time for dinner.
Three. Two. One. Jump! /
And nothing happens.
He just floats there, right next to the station. /
Because the station is racing around Earth at about seventeen thousand miles an hour.
And so is Chuck.
So he doesn't fall down. He falls around.
One trip around the planet takes ninety minutes. Then he does it again. And again.
Somewhere down there, his dinner is getting cold. /
Chuck would like to come back inside now.
But the dog locked the door. /
Would you open it?

driving a car to the Moon | What If You Could Drive to the Moon?
What if you could drive a car to the Moon?
Chuck goes first.
He puts a pizza in the oven. He'll be right back. /
The road goes straight up, and he's doing sixty.
After about an hour, he's already in space.
Easy! He's basically there. /
He is not basically there.
The Moon is two hundred and forty thousand miles away.
At this speed, that's more than five months. Without stopping.
And the dog needs to pee. /
Five months later, they finally arrive.
Chuck parks. Chuck gets out. Chuck is so proud.
And then he remembers the pizza. /
Would you drive back?

one single day on Venus | What If You Spent One Day on Venus?
What if you spent just one day on Venus?
Chuck goes first.
It's a bet. Stay one day, win a free pizza.
One day? Easy. He only packed sunglasses. /
It's nine hundred degrees outside. But Chuck isn't worried. It's just one day.
So he waits for the sun to go down.
And he waits. And he waits. /
Because Venus turns very, very slowly.
One day there lasts almost four months. /
So Chuck misses work. Chuck misses his birthday.
The dog read the rules first. So the dog stayed home.
And it's eating the pizza. /
Would you have read the rules?

jumping onto a cloud | What If You Jumped Onto a Cloud?
What if you jumped onto a cloud?
Chuck goes first.
It looks like the softest bed in the world.
And a cloud can weigh a million pounds. So it must be strong, right?
Chuck grabs his pillow, and jumps out of the plane.
And he goes straight through. /
Because a cloud is not a bed. It's tiny drops of water, floating far apart.
So Chuck didn't get a nap. He got a shower. /
Now he's wet, he's cold, and he's still a mile up.
And he left his parachute in the plane, to make room for the pillow. /
The dog did not bring a pillow. /
What would you have packed?

every insect disappears | What If Every Insect Disappeared Tonight?
What if every insect disappeared tonight?
Chuck goes first.
No mosquitoes! This is the best summer of his life.
To celebrate, he buys a chocolate ice cream.
But chocolate comes from cocoa trees.
And cocoa flowers need tiny flies to make new beans.
So no flies, no beans. And no more chocolate. /
Okay. Chuck will just eat apples.
But apple trees need bees. /
Fine. He goes to the park and looks at the cows.
And who used to clean up after the cows? Beetles. /
Now Chuck has no chocolate, no apples, and one very dirty shoe. /
Would you bring the mosquitoes back?

the Moon is twice as close | What If the Moon Was Twice as Close?
What if the Moon was twice as close?
Chuck goes first.
It would look huge, so he goes to the beach for the best view.
And it's beautiful. But the Moon also pulls on the sea.
That's what makes the tides. And now, the tides are eight times stronger.
So first, the water goes away. Far, far away. /
Chuck is thrilled. Look at all these shells!
He walks out to get them. One mile. Two miles.
The dog is running the other way. /
Because all that water has to come back.
Chuck now has forty shells, and one very big wave. /
Would you drop the shells?

rain without air to slow it down | What If Nothing Slowed Down the Rain?
What if the air stopped slowing down the rain?
Chuck goes first.
He's not worried. He has an umbrella.
Normally, air holds the raindrops back. Big ones land at about twenty miles an hour.
But without that, they just keep getting faster.
From one mile up, a drop would land at about four hundred miles an hour.
Here comes the first one. /
That was the umbrella. /
So Chuck hides under a cow. Smart.
But the cow doesn't want to be here either. The cow leaves. /
And Chuck looks up.
That was only the first drop. /
Where would you hide?

all the ocean water disappears | What If the Ocean Was Suddenly Empty?
What if all the water in the ocean disappeared?
Chuck goes first.
The bottom of the sea is full of lost ships. About three million of them.
And lost ships mean treasure. /
So Chuck fills his pockets. Then his hoodie. Then the dog.
And he keeps walking down, because the best stuff is always deeper.
The deepest place is almost seven miles down.
Finally, he's there. He's the richest man on Earth. /
Then something drips on his head.
The water is coming back. /
Chuck can carry the gold, or he can run. Not both.
The dog has already dropped the gold. /
Would you drop it?

flying by flapping your arms | What If You Could Fly by Flapping Your Arms?
What if you could fly by flapping your arms?
Chuck goes first.
On Earth, this is just embarrassing. /
But on Titan, a moon of Saturn, it could really work.
The air is thicker there, and you weigh seven times less.
So Chuck puts on some wings, and he flaps.
And he flies! He actually flies! /
There's just one problem. It's almost three hundred degrees below zero.
So his arms get cold, and he flaps slower. And slower.
And now, Chuck is a flying ice cube. /
Without the flying. /
The dog brought a heater. The dog is not sharing. /
Would you still try it?

Earth squeezed to the size of a marble | What If Earth Was the Size of a Marble?
What if Earth was squeezed to the size of a marble?
Chuck goes first.
It's so small now. He wants to put it in his pocket.
But all of Earth is still in there. Every mountain, every ocean, every cow.
And that much stuff in something so small makes a black hole. /
But Chuck wants a closer look.
He goes in feet first.
And the closer you are, the harder it pulls.
So it pulls his feet harder than his head.
And Chuck gets longer. And longer. /
Well, he always wanted to be tall. /
The dog is not impressed. The dog was born like this. /
Would you have touched it?

an elevator to space | What If an Elevator Went to Space?
What if an elevator went all the way to space?
Chuck goes first.
He brings the dog, and one sandwich.
The top floor is twenty-two thousand miles up.
And this elevator does forty miles an hour. So the ride takes twenty-three days. /
After one hour, the sandwich is gone.
After one day, Chuck knows the whole elevator song.
After one week, he's singing it to the dog.
After three weeks, the dog stops looking at him. /
Day twenty-three. Ding! The doors open. Chuck made it! /
And the dog pushes the button for the ground floor. /
Would you take the stairs?

sinking five miles into the ocean | What If You Sank Five Miles Into the Ocean?
What if you sank five miles into the ocean?
Chuck goes first.
He has a flashlight, and a lot of confidence.
But water is heavy. And the deeper he goes, the more water is on top of him.
After one mile, it's completely dark.
After three miles, Chuck is a little bit shorter. /
After five miles, it's like an elephant standing on your toe.
On every toe. And on the rest of you. /
So Chuck is now a pancake.
And then, a little fish swims by. It lives here. It's totally fine. /
The fish looks at Chuck. Chuck looks at the fish.
The fish feels sorry for him. /
Would you say hello?

a photo next to a black hole | What If You Flew Too Close to a Black Hole?
What if you flew too close to a black hole?
Chuck goes first.
He just wants one photo. He tells his friends he'll be back in five minutes.
But very close to a black hole, time runs slower.
So for Chuck, it's five minutes.
For his friends, it's five years. /
The pizza they ordered is very cold.
They moved away. They got married. The dog has a job now. /
And here comes Chuck! He did it! He got the photo!
He shows it to everybody.
His eyes are closed. /
So he goes back to take another one. /
Would you wait for him?

sound disappears for one day | What If Sound Disappeared for One Day?
What if sound disappeared for one day?
Chuck goes first.
No alarm clock. He sleeps until noon. Great day so far.
Then he goes outside and shouts as loud as he can. Nobody turns around. /
So Chuck starts telling people the truth.
He tells his boss that the job is boring.
He tells Grandma that her soup is terrible.
They just smile and wave. /
So now Chuck gets brave. He walks into a full stadium, and he screams his biggest secret.
And at that exact second, the sound comes back. /
Fifty thousand people now know that Chuck sleeps with a teddy bear. /
What would you have screamed?

standing on the Sun for one second | What If You Stood on the Sun for One Second?
What if you stood on the Sun for one second?
Chuck goes first.
He's not stupid. He goes at night. /
The Sun does not have a night. /
But Chuck has a backup plan. Sunglasses.
It's about ten thousand degrees. So that was the end of the sunglasses. /
And there's nothing to stand on. The Sun is just a giant ball of hot gas.
So Chuck starts to sink.
And he sinks fast, because here, he weighs as much as a small truck. /
One second is over. Chuck is home again.
He has the best tan of his life. Except around the eyes. /
Would you try two seconds?
"""


def _parse() -> list[dict]:
    from .chuck_shots import SHOTS
    out = []
    for block in TEXT.strip().split("\n\n"):
        head, *rows = block.split("\n")
        topic, title = [x.strip() for x in head.split("|")]
        out.append({"topic": topic, "title": title, "direction": SHOTS.get(topic),
                    "lines": [{"say": r.rstrip(" /"), "gap": .42 if r.endswith("/") else .15 if i == 0 else .22} for i, r in enumerate(rows)]})
    return out


READY = [{k: e[k] for k in ("topic", "title", "lines", "direction")} for e in (JUMP, HOLE)] + _parse()
READY.insert(1, READY.pop(2))     # da se dvije epizode s gotovom režijom ne nižu jedna za drugom


def next_ready(recent: list[str]) -> dict | None:
    used = {str(t).lower() for t in recent}
    return next((e for e in READY if e["topic"].lower() not in used), None)


def by_title(text: str) -> dict | None:
    """Ako je upisana tema zapravo naslov gotove epizode, napravi baš nju (npr. ponovo)."""
    n = lambda x: "".join(ch for ch in str(x).lower() if ch.isalnum())
    return next((e for e in READY if n(text) in (n(e["topic"]), n(e["title"]), n(e["lines"][0]["say"]))), None)
