/** Learner profiles written by the team from its research. They describe who LearnMate is designed for, not measured results. */
export type Story = { id: string; name: string; need: string; steps: { title: string; text: string; links?: [string, string][] }[] };

export const STORIES: Story[] = [
  { id: 'catching-up', name: 'Catching up', need: 'Reliable explanations, and a way to recover missed notes.', steps: [
    { title: 'A missed class', text: 'The next lesson is close, and there is a gap to fill first.' },
    { title: 'Scattered notes', text: 'Friends’ notes are incomplete, and it is hard to tell which source to trust.' },
    { title: 'Find a clear source', text: 'Read a checked answer, and put your own notes on one shelf.', links: [['/answers', 'Answer library'], ['/notes', 'My PDFs']] },
    { title: 'Work out what is still missing', text: 'Turn the notes into a study view, then ask about the parts that do not make sense.', links: [['/study-views', 'Study views'], ['/tutor', 'Study assistant']] },
  ] },
  { id: 'concept-first', name: 'Understanding before doing', need: 'To get the idea before starting the coursework.', steps: [
    { title: 'A hard concept', text: 'An assignment depends on something that does not feel clear yet.' },
    { title: 'Dense explanations', text: 'Long answers hide the reasoning, and copying a solution hides the gap.' },
    { title: 'Build it up', text: 'Ask for an explanation in small steps, then test it with an experiment or a quiz.', links: [['/tutor', 'Study assistant'], ['/labs', 'Labs and guides'], ['/quizzes', 'Quizzes']] },
    { title: 'Explain it back', text: 'Compare what happened with what you predicted, in your own words.', links: [['/labs', 'Open an experiment']] },
  ] },
  { id: 'building-skills', name: 'Studying and building skills', need: 'To find useful material quickly, and connect study with practical work.', steps: [
    { title: 'A full week', text: 'Coursework, revision and job applications all want the same hours.' },
    { title: 'Too much searching', text: 'Finding one good explanation across long books takes most of the evening.' },
    { title: 'Make a study view', text: 'Search the science library, add your own PDFs, and shape them into flashcards.', links: [['/labs/library', 'Science library'], ['/study-views', 'Study views']] },
    { title: 'Use it', text: 'Practise remembering with a quiz, or making a decision with a career task.', links: [['/quizzes', 'Quizzes'], ['/career', 'Career lab']] },
  ] },
  { id: 'with-others', name: 'Learning with others', need: 'To keep track of goals, learn with friends, and see progress.', steps: [
    { title: 'Many things to do', text: 'Study tasks and bigger goals compete all week.' },
    { title: 'Losing the thread', text: 'Reminders, progress and friends all live in different places.' },
    { title: 'Plan, then connect', text: 'Write down one goal, then find people working on the same thing.', links: [['/goals', 'Goals'], ['/communities', 'Communities'], ['/rooms', 'Study rooms']] },
    { title: 'Talk it over', text: 'Bring a question to the group, keep notes, and choose the next step.', links: [['/communities', 'Open communities'], ['/rooms', 'Find a room']] },
  ] },
];
