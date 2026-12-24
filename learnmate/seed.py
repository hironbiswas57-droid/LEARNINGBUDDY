"""Small local learning catalog and development-only demo account."""

from datetime import date, timedelta
from .config import settings
from .db import db
from .security import password_hash


# Paragraphs are separated by a new line. A course's length is worked out from its lessons, so it stays right when they change.
LESSONS = [
    ("lesson-research", "course-design", "Start with the real problem", """Good product work begins with a specific person and a specific moment. "Students need a better planner" is a guess about everyone. "Asha has four deadlines in one week, and she finds out about the last one the night before" is a problem you can work on.
The difference matters because a solution can only be judged against something definite. You can ask whether a design would have helped Asha on that evening. You cannot ask whether it helps "students".
To find a real problem, ask people about the last time something happened, not about what they would like. "Tell me about the last deadline you missed" brings back details: where they were, what they had tried, and what it cost them. "Would you use a planner app?" brings back politeness.
Then write the problem in one sentence with four parts: who, when, what goes wrong, and why it matters to them. If your sentence contains a solution, such as "she needs reminders", take it out. Reminders are one possible answer, and you do not yet know that they are the best one.
Try it: ask one person about the last time they lost track of something. Write their problem in one sentence with those four parts. Read it back to them and change it until they say "yes, exactly".""", 1),
    ("lesson-signals", "course-design", "Find the useful signals", """People rarely tell you what to build, but they show you where it hurts. Look for repeated behaviours, workarounds, and moments of friction.
A workaround is the strongest signal. If someone photographs the whiteboard, emails it to themselves, and renames the file, they are already paying for a solution with their time. That tells you the need is real, and it shows which steps matter to them.
Repetition is the second. One person's complaint may be a bad day. The same hesitation from four people, at the same step, is a pattern. Write down what people did separately from what you think it means, so you can count the first without being swayed by the second.
Friction is the third: a pause, a sigh, a tab opened to look something up. These are easy to miss, because people blame themselves and carry on. Watch quietly and wait before you help.
Be careful with opinions about the future. "I would definitely use that" costs nothing to say. What someone did last week is better evidence than what they promise for next week.
Try it: watch someone do an everyday task on a phone, without helping. Make two columns, "what I saw" and "what I think it means". Circle anything that happened more than once, then pick the one signal you would look into first.""", 2),
    ("lesson-python-data", "course-python", "Give data a name", """A variable gives a value a name, so you can use it again. In Python you write the name, an equals sign, and the value:
`minutes = 25`
Read the equals sign as "now refers to", not as "is equal to". Python works out the right-hand side first, and then attaches the name to the result. That is why this line makes sense, even though it would be nonsense in algebra:
`minutes = minutes + 5`
Python takes the old value, 25, adds 5, and makes `minutes` refer to 30.
Every value has a type. `25` is a whole number, `2.5` is a decimal number, and `"25"` in quotation marks is text. The type decides what an operation does: `25 + 25` gives `50`, but `"25" + "25"` gives `"2525"`, because adding two texts joins them. Mixing them, as in `"25" + 25`, stops with an error. Use `int("25")` to turn that text into a number.
Choose names that say what the value means. `minutes_left` explains itself a week later, and `x` does not. Names can contain letters, digits, and underscores, but they cannot start with a digit.
Try it: predict what this prints before you run it. `a = 3`, then `b = a`, then `a = 10`, then `print(b)`. It prints 3. `b` was attached to the value 3, and giving `a` a new value does not change that.""", 1),
    ("lesson-python-loops", "course-python", "Repeat with loops", """A loop lets a program repeat a small instruction for each item in a collection. Suppose you have a list of study times:
`times = [20, 35, 15]`
You could add them by hand, but a loop works for three numbers or three thousand:
`total = 0`
`for minutes in times:`
`    total = total + minutes`
`print(total)`
Python takes the first item, 20, names it `minutes`, and runs the indented line. Then it does the same with 35, and with 15. The indentation is not decoration: it marks which lines are repeated. `print(total)` is not indented, so it runs once, after the loop, and shows 70.
To follow a loop, make a small table with one row for each turn. Here `total` starts at 0 and becomes 20, 55, and 70. Most mistakes show up in such a table at once. If you put `total = 0` inside the loop, for example, it starts again on every turn, and you end with 15.
When you need to repeat something a set number of times, use `range`. `for turn in range(3):` runs three times, with `turn` as 0, 1, and 2. Counting starts at zero, and stops before the number you give.
Try it: change the loop so that it adds only times of 20 minutes or more. You need one extra line, `if minutes >= 20:`, with the addition indented under it. Work out the answer with a table first. It should be 55.""", 2),
    ("lesson-writing-claim", "course-writing", "Make one clear claim", """A useful paragraph starts with one idea that it can support. That idea is a claim: a sentence someone could reasonably disagree with.
"This essay is about school uniforms" is a topic. Nobody can disagree with it, so there is nothing to prove. "Uniforms make mornings easier for families, but they do not reduce bullying" is a claim. A reader now knows what you think, and expects reasons.
Test a claim with two questions. Could a sensible person say no? If not, it is a fact or a topic. Could you support it in the space you have? If not, it is too big. "Technology is changing the world" would need a library. "Our class remembers more when we take notes by hand" needs a page and some evidence.
Once you have the claim, let it decide what stays. Each sentence in the paragraph should give a reason, an example, or a limit to the claim. If a sentence is interesting but does none of these, move it somewhere else. This is often the hardest part of editing, and it makes the biggest difference.
Say how sure you are. "Often", "in this survey", and "for new readers" are not weak words when they are true. They tell the reader exactly how far the claim goes, and make it harder to knock down.
Try it: take a paragraph you have written and underline its claim. If you cannot find one, write the sentence you wish were there and put it first. Then cross out anything that does not support it.""", 1),
]


def seed() -> None:
    with db() as connection:
        subjects = [("design", "Product design", "#7067f0"), ("science", "Data science", "#55b6a4"), ("writing", "Writing", "#e4a75b"), ("biology", "Biology", "#72ad8d"), ("physics", "Physics", "#6489c5"), ("chemistry", "Chemistry", "#d77770")]
        connection.executemany("INSERT OR IGNORE INTO subjects(id,name,color) VALUES(?,?,?)", subjects)
        courses = [
            ("course-design", "design", "Designing for people", "Learn to turn a messy problem into a thoughtful product experience.", "Intermediate", 155, 13, 99),
            ("course-python", "science", "Python, one idea at a time", "Build a sturdy foundation in Python through short, practical lessons.", "Beginner", 210, 13, 99),
            ("course-writing", "writing", "Write with clarity", "Shape a clear argument and make every sentence do useful work.", "Beginner", 125, 13, 99),
        ]
        connection.executemany("INSERT OR IGNORE INTO courses(id,subject_id,title,description,level,duration_minutes,age_min,age_max) VALUES(?,?,?,?,?,?,?,?)", courses)
        connection.executemany("""INSERT INTO lessons(id,course_id,title,kind,content,order_index) VALUES(?,?,?,'lesson',?,?)
            ON CONFLICT(id) DO UPDATE SET content=excluded.content WHERE content<>excluded.content""", LESSONS)
        if settings.environment == "development":
            user_id = "demo-learner"
            connection.execute("INSERT OR IGNORE INTO users(id,email,password_hash,display_name,role,age_bracket) VALUES(?,?,?,?,?,?)", (user_id, "demo@learnmate.ai", password_hash("LearnMate123!"), "Maya Chen", "LEARNER", "adult"))
            connection.execute("INSERT OR IGNORE INTO learner_profiles(user_id,education_level,learning_pace,interests,daily_target_minutes,xp,streak_days) VALUES(?,?,?,?,?,?,?)", (user_id, "University", "Visual", '["Product design", "Behavioral science", "Writing"]', 60, 1240, 8))
            connection.executemany("INSERT OR IGNORE INTO course_enrollments(user_id,course_id,progress) VALUES(?,?,?)", [(user_id, "course-design", 0.68), (user_id, "course-python", 0.32), (user_id, "course-writing", 0.85)])
            today = date.today()
            goals = [("goal-research", "Read one research note", "Designing for people", today.isoformat(), 0, "Learning"), ("goal-practice", "Practice for 20 minutes", "Python, one idea at a time", today.isoformat(), 0, "Practice"), ("goal-review", "Review your design notes", "Designing for people", today.isoformat(), 1, "Review")]
            connection.executemany("INSERT OR IGNORE INTO learning_goals(id,user_id,title,detail,due_date,completed,category) VALUES(?,?,?,?,?,?,?)", [(g[0], user_id) + g[1:] for g in goals])
            sample_minutes = [18, 24, 32, 28, 48, 26, 42]
            connection.executemany("INSERT OR IGNORE INTO streak_records(user_id,record_date,minutes) VALUES(?,?,?)", [(user_id, (today - timedelta(days=6-index)).isoformat(), sample_minutes[index]) for index in range(7)])
            connection.execute("INSERT OR IGNORE INTO streak_records(user_id,record_date,minutes) VALUES(?,?,?)", (user_id, (today - timedelta(days=7)).isoformat(), 21))
            connection.execute("INSERT OR IGNORE INTO achievements(id,user_id,badge_key) VALUES(?,?,?)", ("badge-first-steps", user_id, "first_steps"))
