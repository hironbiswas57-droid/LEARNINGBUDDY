# STEM teaching guide

The bundled `data/academic_stem_tutoring_qa.json` contains example questions and generated answers. LearnMate extracts structural signals such as definitions, worked steps, notation, examples, assumptions, and takeaways. It groups these signals by subject and question type. It does not treat the example answers as verified evidence or send their full text to the model.

The tutor combines the observed patterns with a curated guide for definitions, calculations, derivations, comparisons, applications, and explanations. Guidance stays proportional to the question. The existing reference retrieval and reviewer remain responsible for supporting and checking factual claims.

## Learning from feedback

When the reviewer rejects a draft, LearnMate records a broad issue category for that question type and subject. Learners can also report an answer issue in the AI Study Buddy. Repeated categories from the past 60 days add focused guidance to later responses in the same subject and question type. Feedback does not automatically become a fact or update model weights.

The dataset-status endpoint reports the imported example count. The source digest avoids rebuilding the guide when the file is unchanged. Changing the bundled file rebuilds the profiles on the next startup.
