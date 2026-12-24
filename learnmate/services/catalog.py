"""Built-in answers, guides, labs, communities, and quizzes."""

import json

from ..db import db


_ANSWERS = [
    ("answer-blue-light", "Physics", "Light", "Why does the sky look blue?", "Why does daylight from a clear sky contain more blue light than red light?", ["Light travels as waves."], ["The atmosphere is clear and the Sun is above the horizon."], ["Sunlight contains many visible wavelengths.", "Air molecules scatter shorter blue wavelengths more strongly than longer red wavelengths.", "Scattered blue light reaches your eyes from many directions across the sky."], "The sky looks blue because air scatters blue sunlight toward us more strongly than red sunlight.", ["The sky is not blue because it reflects the ocean.", "Near sunrise and sunset, sunlight crosses more atmosphere, so much of the blue light scatters away before it reaches you."], [{"label":"NASA Space Place","url":"https://spaceplace.nasa.gov/blue-sky/"}], ["physics","light","atmosphere"], "expert_verified", 0.98),
    ("answer-fractions", "Mathematics", "Fractions", "Why do we need a common denominator to add fractions?", "How can fractions with differently sized parts be combined fairly?", ["A fraction names equal parts of a whole."], ["The wholes being compared are the same size."], ["A denominator tells us the size of each part.", "Rewrite both fractions using equal-sized parts.", "Add the numerators while keeping that shared part size."], "Only like-sized parts can be added directly; a common denominator makes the units match.", ["Do not add denominators when adding fractions.", "Use the least common denominator when it keeps the arithmetic simple."], [{"label":"OpenStax Prealgebra","url":"https://openstax.org/"}], ["math","fractions","number sense"], "community_verified", 0.91),
    ("answer-crow-tools", "Biology", "Animal cognition", "How can a crow make a tool without being shown how?", "What can learning and problem-solving explain about a young crow making a tool?", ["Animals can learn from experience and explore objects."], ["A study result describes the tested birds and task, not every crow in every situation."], ["A bird can notice how an object behaves.", "It can try actions, keep useful ones, and adjust after failure.", "Researchers compare this behavior with observation and social learning to understand what the result supports."], "Tool use can emerge from exploration and learning; one experiment alone cannot prove a human-like plan.", ["Avoid saying one study proves all crows are born knowing how to make tools.", "Separate what researchers observed from explanations of why it happened."], [{"label":"Nature","url":"https://www.nature.com/articles/433121a"}], ["biology","research","animal minds"], "ai_reviewed", 0.82),
]

_GUIDES = [
    ("guide-science", "Science", "Read a science question like an investigator", "All levels", {"approach":["Preview diagrams, headings, and units before reading.","Name the claim, the evidence, and the method separately.","Ask what would change the result and what the study cannot show."],"prioritize":["Core vocabulary","Cause and effect","Evidence quality"],"practice":["Explain the result without jargon.","Draw the process from memory."]}, 1),
    ("guide-mathematics", "Mathematics", "A strategy for unfamiliar problems", "All levels", {"approach":["Translate the prompt into knowns and unknowns.","Draw a model or choose a representation.","Solve one step at a time and check the units."],"prioritize":["Prerequisites","Worked examples","Retrieval practice"],"practice":["Estimate before calculating.","Substitute your result back into the question."]}, 2),
    ("guide-humanities", "Humanities", "Read closely, then build an argument", "All levels", {"approach":["Read once for the main claim.","Mark evidence and the perspective behind it.","Compare sources before forming a conclusion."],"prioritize":["Context","Evidence","Counterarguments"],"practice":["Summarize a source in one sentence.","Explain what evidence would weaken your view."]}, 3),
]

_LABS = [
    ("lab-paper-bridge", "Engineering", "How much can a paper bridge hold?", "How does folding a sheet change its strength?", ["Two identical sheets of paper","Books or blocks","Small coins","A flat table"], ["Predict which fold will hold more weight.","Rest one flat sheet between two supports.","Add coins one at a time and record the count.","Fold the second sheet into an accordion and repeat.","Compare results and sketch the load path."], ["Keep the bridge low over the table.","Use small, light objects and stop if a stack becomes unstable."], ["What changed besides the material amount?","How would you make the comparison fairer?"]),
    ("lab-evaporation", "Earth science", "Where does a puddle go?", "Which conditions change how quickly water evaporates?", ["Three small plates","A spoon of water per plate","A timer","A sunny and a shaded location"], ["Add the same amount of water to each plate.","Place plates in different safe locations.","Record the water line at regular intervals.","Compare temperature, airflow, and light."], ["Keep water away from electrical devices.","Do not use heat sources or leave water where someone could slip."], ["Which variable changed most?","What would you control in a second trial?"]),
    ("lab-paper-airplane", "Physics", "Can a paper airplane reveal drag?", "How do wing shape and launch angle affect flight distance?", ["One sheet of paper","A measuring tape","A clear indoor lane"], ["Fold one baseline plane and predict its range.","Mark a launch line and use the same gentle throw each time.","Record three distances.","Change one fold only, then repeat the trials."], ["Throw only in a clear area away from faces and fragile objects."], ["Why repeat three trials?","Which change affected lift or drag?"]),
]

_COMMUNITIES = [
    ("community-science", "Wonder Lab", None, 13, 17, "general", "A teen space for questions across science."),
    ("community-make", "Make & Imagine", None, 13, 17, "general", "Share creative projects and learn by making."),
    ("community-study", "Study Commons", None, 18, 99, "general", "A welcoming place for adult learners to study together."),
    ("community-general-teen", "Teen Commons", None, 13, 17, "general", "Meet other teen learners and share what you are working on."),
    ("community-general-adult", "Learner Commons", None, 18, 99, "general", "A general community for adult learners."),
    ("community-biology-teen", "Biology Field Lab", "biology", 13, 17, "subject", "Cells, ecosystems, health, and living systems."),
    ("community-biology-adult", "Biology Exchange", "biology", 18, 99, "subject", "Discuss biology questions and discoveries."),
    ("community-physics-teen", "Physics Playground", "physics", 13, 17, "subject", "Explore motion, light, energy, and the universe."),
    ("community-physics-adult", "Physics Exchange", "physics", 18, 99, "subject", "Discuss physics ideas and problem solving."),
    ("community-chemistry-teen", "Chemistry Lab Notes", "chemistry", 13, 17, "subject", "Talk molecules, materials, and safe chemistry."),
    ("community-chemistry-adult", "Chemistry Exchange", "chemistry", 18, 99, "subject", "Discuss reactions, materials, and chemistry concepts."),
]

_QUIZZES = [
    ("quiz-science-signals", "course-python", "Science of signals", "quiz"),
]


def seed_catalog() -> None:
    with db() as connection:
        for item in _ANSWERS:
            answer_id, subject, topic, question, restatement, prerequisites, assumptions, steps, takeaway, pitfalls, sources, tags, status, confidence = item
            connection.execute("""INSERT OR IGNORE INTO curated_answers(id,subject,topic,question,restatement,prerequisites,assumptions,steps,final_takeaway,pitfalls,sources,tags,verification_status,confidence)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", (answer_id, subject, topic, question, restatement, json.dumps(prerequisites), json.dumps(assumptions), json.dumps(steps), takeaway, json.dumps(pitfalls), json.dumps(sources), json.dumps(tags), status, confidence))
        for item in _GUIDES:
            guide_id, subject, title, level, body, order = item
            connection.execute("INSERT OR IGNORE INTO subject_guides(id,subject,title,level,guide,sort_order) VALUES(?,?,?,?,?,?)", (guide_id, subject, title, level, json.dumps(body), order))
        for item in _LABS:
            lab_id, subject, title, question, materials, steps, safety, reflections = item
            connection.execute("INSERT OR IGNORE INTO practical_labs(id,subject,title,question,materials,steps,safety_notes,reflection_prompts) VALUES(?,?,?,?,?,?,?,?)", (lab_id, subject, title, question, json.dumps(materials), json.dumps(steps), json.dumps(safety), json.dumps(reflections)))
        connection.executemany("INSERT OR IGNORE INTO communities(id,name,subject_id,age_min,age_max,is_moderated,kind,description) VALUES(?,?,?,?,?,1,?,?)", _COMMUNITIES)
        connection.execute("INSERT OR IGNORE INTO assessments(id,course_id,title,assessment_type) VALUES(?,?,?,?)", _QUIZZES[0])
        if not connection.execute("SELECT 1 FROM questions WHERE assessment_id=? LIMIT 1", (_QUIZZES[0][0],)).fetchone():
            questions = [
                ("q-signal-units", "quiz-science-signals", "Why should you estimate before calculating?", ["To check whether a result is plausible", "To make every answer a whole number", "To avoid showing your reasoning"], "To check whether a result is plausible", "An estimate gives you a quick reasonableness check.", 1),
                ("q-signal-variable", "quiz-science-signals", "In a fair experiment, what should you change first?", ["Several factors at once", "One factor while keeping others steady", "The result you hope to see"], "One factor while keeping others steady", "Changing one factor helps you connect a cause to an observed result.", 1),
            ]
            connection.executemany("INSERT INTO questions(id,assessment_id,prompt,options,answer_key,explanation,difficulty) VALUES(?,?,?,?,?,?,?)", [(q[0], q[1], q[2], json.dumps(q[3]), q[4], q[5], q[6]) for q in questions])
