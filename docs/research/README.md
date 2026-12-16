# LearnMate research collection

Open the [interactive research atlas](index.html) for clickable mind maps, an explanatory AI system design, a synthesized empathy map, an ecosystem iceberg, persona cards, and the survey chart.

## What is included

- A normalized JSON snapshot of the 46-response survey, four anonymized persona syntheses, Assignment 1 interview themes, the Assignment 2 interview guide, and Assignment 4 ideation directions.
- The survey chart image and source charts PDF available in the project folder.
- Compressed copies of the three non-personal team boards: the problem mind map, system-design mind map, and ecosystem board.
- Interactive diagrams that let readers inspect evidence notes, assumptions, actors, and relationships.

## Evidence status

The survey is descriptive (`n = 46`), with no supplied date, recruitment method, or sampling frame. App selections may overlap. Do not interpret this snapshot as representative or causal.

Assignment 1 reports two prior interviews. Its themes and quote wording are team-supplied, and the assignment asks for exact quote wording, attribution, and consent to be checked against the recording. The interactive atlas uses paraphrased themes and omits verbatim quotes.

Assignment 2 plans four new independent interviews and a ten-question guide. The document says that recordings and notes were pending/not supplied. The four personas included here come from existing team-prepared persona documents; they are not presented as those four new interviews.

Persona cards separate reported behaviours and needs from interpretations. They are synthesized design inputs, not verified direct observations. The empathy map and iceberg also contain interpreted patterns; their UI marks evidence versus hypotheses.

## Privacy and source handling

The source persona PDFs contain participant names, demographic information, and verbatim statements. Those raw files are not copied into this public-ready research pack. The pack uses pseudonymous IDs (P1-P4) and condensed, non-identifying summaries. Keep any source recordings, transcripts, and identifiable records in access-controlled storage; publish verbatim quotations only after confirming consent and attribution.

Only the survey graph source files and non-identifying concept boards are copied into `assets/`. Assignment PDFs and unrelated textbook PDFs are not part of this research pack.

## Source inventory

Inputs reviewed from the workspace:

- `user personna and research/assignment -1/assignment_1[learnmate-ai].pdf`
- `user personna and research/assignment 2/Assignment_2_LearnMate_AI.pdf` and `.docx`
- `user personna and research/user persona/Participant-1...Participant-4...-Refined.pdf`
- `user personna and research/assignment 3/Assignment_3_LearnMate_AI_Personas.pdf`
- `user personna and research/assignment 4/Assignment_4_LearnMate_AI_Ideation.pdf`
- `user personna and research/survey/Graphs and Charts for the survey.pdf`
- `user personna and research/assignment 2/survey_results_compact.png`
- Three team concept boards in `user personna and research/mind maps and design charts/`

## Open locally

Serve the repository root so the browser can load the JSON data file from `data/`:

```sh
python -m http.server 8000
```

Then open <http://127.0.0.1:8000/docs/research/>. The atlas uses local HTML, CSS, JavaScript, and JSON files without a framework or runtime package install.
