# Problem, personas, and learner journeys

The research framing behind LearnMate. It was written before the current workspace, so some screens now have other names.

## The problem we are solving

### Detailed problem statement

College students preparing for semester or annual assessments often have to move among textbooks, PDFs, and class notes while keeping up with ongoing classes. The challenge is not syllabus length alone. Learners may have difficulty finding what they need, deciding what deserves attention, revising ideas coherently, and seeing how a concept applies outside an exam or textbook. When these tasks compete for time, students can experience a gap between book-based learning and the practical questions, decisions, and problems they encounter in everyday life. LearnMate treats this as a focused design opportunity: understand one student group in one recurring study situation before deciding what support would help.

The project is also concerned with relevance in a changing world. Students need opportunities to connect subject knowledge to familiar examples, experiments, current problems, and possible future skills. A definition or formula can feel remote when learners cannot see what it explains, where it is useful, or how it relates to another subject. Those connections should be selected carefully: begin with the subject that best explains the question, then add a supporting perspective only when it makes the idea clearer. Cross-subject references should make understanding more intuitive, not add technical detail for its own sake.

Attention and active thinking are further design considerations. The project’s starting hypothesis is that a stream of short, low-effort content—including AI-generated material that supplies answers without inviting thought—can make sustained academic engagement harder. Treat this as a hypothesis, not a finding about every student. The opportunity is to use technology in ways that ask learners to predict, brainstorm, test, explain, and reflect. AI should help make a topic approachable, provide a useful next step, or connect a learner to relevant material; it should not silently replace the learner’s reasoning or present uncertain information as established fact.

The available assignment material frames a narrow research starting point: college students managing study preparation around upcoming assessments while moving among books, PDFs, and notes. It also calls for direct observation, at least two participant interviews with permission, three evidence-based observations, and two short exact participant quotes. The video’s opening narration is research framing, not a participant statement; visual setups alone do not establish what interviewees said, did, or consented to. Therefore, the assignment evidence must be transcribed and checked before any specific difficulty, quote, or pattern is described as a finding. With a small interview sample, any emerging pattern remains preliminary and should not be generalized to all learners.

The problem statement should remain solution-neutral: **College students preparing for upcoming assessments need a manageable way to locate, organize, and make sense of their study materials during ongoing classes, because fragmented preparation can make it harder to revise with confidence and connect concepts to their use beyond the exam.** This wording is a research hypothesis until participant evidence verifies the need and its consequences. A guiding question is: **How might we help these students make assessment preparation clearer and more connected to real use, while preserving their time, attention, and ownership of the learning process?**

LearnMate’s product direction explores possible responses through short timed brainstorming, hands-on problem-based labs, interactive graphs and diagrams, quick quizzes, small achievement badges, supportive streaks, and live or offline group sessions. These are concept directions to investigate, not assumptions that one app or feature will solve the problem. Early concepts should be meaningfully different, sketched simply, and compared against what participants actually need. The goal is practical, engaging learning that strengthens a student’s ability to think and apply ideas—not more content for its own sake.


## Research collection

Explore the [interactive research atlas](index.html) for the survey snapshot, anonymized persona synthesis, Assignment 1 themes, Assignment 2 interview guide, interactive problem mind map, proposed AI system design, empathy map, and ecosystem iceberg. The pack labels survey findings, participant-reported themes, and design hypotheses separately. It excludes raw persona PDFs and unverified quotations; four new Assignment 2 interview records were planned but were not present in the supplied materials. See [research evidence and privacy notes](README.md).

### Survey and research assets

**Survey snapshot (46 responses)**

![LearnMate survey results: respondent mix, reported study-answer issues, and learning-tool feedback](assets/survey-results.png)

[Open the original survey charts PDF](assets/survey-charts-source.pdf) · [View the structured research data (JSON)](../../data/research-data.json) · [Read evidence and privacy notes](README.md)

**Original team research boards**

<a href="assets/source-problem-mind-map.webp"><img src="assets/source-problem-mind-map.webp" width="48%" alt="Problem mind map: study friction and learning needs"></a>
<a href="assets/source-system-design.webp"><img src="assets/source-system-design.webp" width="48%" alt="LearnMate system design board"></a>
<a href="assets/source-ecosystem-board.webp"><img src="assets/source-ecosystem-board.webp" width="70%" alt="LearnMate ecosystem iceberg board"></a>

Select a board image to open it at full size. The [interactive research atlas](index.html) includes interactive versions of the mind map, system design, anonymized empathy map, persona summaries, and ecosystem iceberg.

## LearnMate user journey and quick guide

[Open the editable flowchart in Figma FigJam](https://www.figma.com/board/8mAGUAPjo35mPszQVlaKPL). The flow below is also rendered here in the README for a quick overview.

1. **Start on the landing page.** Choose **Continue as guest** to explore public features, or create an account/sign in to save learning and use personal workspace features.
2. **Explore as a guest.** Browse curated answers, Curiosity articles, guides, labs, quizzes, and listed sessions. Sign in when prompted to save work or enter a restricted space.
3. **Choose a study goal in the learner workspace.** Ask the AI Study Buddy, then review its structured explanation and source links. Continue with a quiz, lab, or visual study tool, and save notes or progress.
4. **Use your study material.** In the PDF Vault, add a study PDF, review extracted notes, then build study views from that material.
5. **Learn with others.** Open a community or live session, check the account and age requirements, and join when eligible. Take notes and return to your learning workspace afterward.

```mermaid
flowchart LR
    start(["Open LearnMate"]) --> landing["Landing page"]
    landing --> entry{"Choose an entry path"}
    entry -->|"Explore first"| guest["Continue as guest"]
    entry -->|"Save learning"| signin["Create account or sign in"]
    guest --> guestSpace["Guest workspace"]
    guestSpace --> browse["Browse public features"]
    browse --> public["Answers, Curiosity, guides, labs, quizzes, sessions"]
    public --> access{"Need saved work or restricted access?"}
    access -->|"Keep browsing"| browse
    access -->|"Yes"| signin
    signin --> learner["Learner workspace"]
    learner --> goal{"Choose a study goal"}
    goal --> buddy["Ask the AI Study Buddy"]
    buddy --> answer["Review structured answer and sources"]
    answer --> practice["Try a quiz, lab, or visual tool"]
    practice --> progress["Save notes and progress"]
    progress --> learner
    goal --> vault["Open the PDF Vault"]
    vault --> upload["Add a study PDF"]
    upload --> views["Review extracted notes and study views"]
    views --> progress
    goal --> community["Open a community or live session"]
    community --> accessCheck{"Account and age eligible?"}
    accessCheck -->|"Yes"| join["Join discussion or session"]
    accessCheck -->|"Sign in needed"| signin
    accessCheck -->|"Not eligible"| browse
    join --> notes["Take notes and revisit learning"]
    notes --> learner
```

## Persona storyboards and the LearnMate idea flow

[Open the interactive FigJam board](https://www.figma.com/board/8mAGUAPjo35mPszQVlaKPL) to pan, zoom, and explore the editable diagrams. The persona stories below are illustrative paths based on four anonymized, team-prepared persona syntheses. They are not new interview findings, direct observations, or proven product outcomes.

### Persona identity cards

- **🙂 P1 · Catch-up and reliability seeker:** wants dependable explanations, a way to recover or organize missed notes, and a simple study flow.
- **🤔 P2 · Concept-first learner:** wants to understand a concept before attempting coursework, with clear steps that support their own reasoning.
- **🧐 P3 · Study and skill builder:** wants concise notes, faster discovery of relevant material, and fewer switches between study tools.
- **😊 P4 · Structure and peer-learning seeker:** wants reminders, group study, visible progress, and affordable access to helpful tools.

The emoji faces are symbolic profile markers, not participant likenesses or measured emotions. These profiles summarize the supplied persona documents; they are not the four planned new interviews.

### How each persona could use LearnMate

```mermaid
flowchart TB
    subgraph p1["P1 | Catch-up and reliability seeker"]
        direction LR
        p1Moment["Missed class; catching up"] --> p1Friction["Notes feel incomplete"] --> p1Features["Curated answers and PDF Vault"] --> p1Action["Organize notes; check sources"] --> p1Support["Designed support: study continuity"]
    end
    subgraph p2["P2 | Concept-first learner"]
        direction LR
        p2Moment["Mechanics coursework"] --> p2Friction["Dense answers; copying concern"] --> p2Features["AI Buddy structured answer"] --> p2Action["Try a quiz or guided lab"] --> p2Support["Designed support: concept understanding"]
    end
    subgraph p3["P3 | Study and skill builder"]
        direction LR
        p3Moment["Heavy workload; many materials"] --> p3Friction["Slow search; tool switching"] --> p3Features["PDF Vault and study views"] --> p3Action["Summarize; recall; practise"] --> p3Support["Designed support: manageable revision"]
    end
    subgraph p4["P4 | Structure and peer-learning seeker"]
        direction LR
        p4Moment["Competing tasks and goals"] --> p4Friction["Needs reminders and connection"] --> p4Features["Daily goals, communities, sessions"] --> p4Action["Plan; discuss; revisit"] --> p4Support["Designed support: steady participation"]
    end
```

### How the research ideas map to app features

This flow brings together the original problem mind map, system-design board, ecosystem board, and the team's learning directions. It marks the intended learner support; impact still needs to be tested with learners.

```mermaid
flowchart LR
    gap["Fragmented study; concepts feel distant from real use"] --> goal["LearnMate: relevant, active, learner-led learning"]
    goal --> understand["Understand"]
    goal --> organize["Organize"]
    goal --> apply["Apply"]
    goal --> collaborate["Collaborate"]
    goal --> continue["Continue"]
    understand --> answer["AI Study Buddy and curated answer library"]
    answer --> clarity["Structured explanations; visible sources and review status"]
    organize --> vault["PDF Vault and visual study tools"]
    vault --> revisit["Turn personal material into notes and recall views"]
    apply --> practice["Guided labs, quizzes, and interactive visuals"]
    practice --> test["Try a concept; observe and explain"]
    collaborate --> peers["Communities and live study sessions"]
    peers --> exchange["Discuss ideas and compare approaches"]
    continue --> rhythm["Daily goals and progress tracking"]
    rhythm --> smallSteps["Choose a manageable next study step"]
    clarity --> reflect["Reflect and choose what to revisit"]
    revisit --> reflect
    test --> reflect
    exchange --> reflect
    smallSteps --> reflect
    reflect --> feedback["Optional feedback for curator review"]
    feedback --> human["Human review can refine shared resources"]
    human -.-> goal
```

Feedback is routed for curator review; it does not automatically retrain the AI model. Badges, streaks, and some timed-activity ideas remain product directions to validate, not guaranteed app outcomes.
