CREATE TABLE career_simulation_attempts (
  id TEXT PRIMARY KEY,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  simulation_id TEXT NOT NULL REFERENCES job_simulations(id) ON DELETE CASCADE,
  selected_option TEXT NOT NULL,
  response_text TEXT NOT NULL,
  score INTEGER NOT NULL CHECK(score BETWEEN 0 AND 100),
  passed INTEGER NOT NULL CHECK(passed IN (0,1)),
  rubric_result TEXT NOT NULL DEFAULT '[]',
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX career_attempts_user_idx ON career_simulation_attempts(user_id,created_at);
CREATE INDEX career_attempts_simulation_idx ON career_simulation_attempts(simulation_id,user_id,score);

CREATE TABLE career_credentials (
  id TEXT PRIMARY KEY,
  credential_code TEXT NOT NULL UNIQUE,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  credential_key TEXT NOT NULL,
  title TEXT NOT NULL,
  evidence TEXT NOT NULL DEFAULT '{}',
  issued_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE(user_id,credential_key)
);
CREATE INDEX career_credentials_user_idx ON career_credentials(user_id,issued_at);

INSERT OR IGNORE INTO skills(id,name,category) VALUES
  ('skill-learning-data','Learning Data Analysis','Data and Research'),
  ('skill-algorithms','Algorithmic Thinking','Software and Computing'),
  ('skill-responsible-ai','Responsible AI Review','AI and Product'),
  ('skill-experiment-design','Experiment Design','Science and Research');

INSERT OR IGNORE INTO job_simulations(id,skill_id,title,content) VALUES
('sim-learning-data','skill-learning-data','Learning Data Analyst','{"role":"Learning Data Analyst","level":"Starter","duration_minutes":12,"scenario":"A learning team notices that many learners leave a lesson after the first activity. The team wants to understand the pattern while respecting learner privacy.","task":"Choose a first analysis step and write how you would explain the evidence to the team.","options":[{"id":"compare-cohorts","label":"Compare completion by activity and learner cohort using aggregated counts, then check whether the pattern repeats."},{"id":"inspect-private","label":"Read individual learner messages and rank students by how often they stop."},{"id":"change-everything","label":"Rewrite the full course immediately and compare total sign-ins next month."}],"correct_option":"compare-cohorts","criteria":[{"label":"Uses a measurable learning signal","terms":["completion","activity","drop-off","progress","metric","rate"]},{"label":"Checks the pattern before acting","terms":["cohort","compare","baseline","repeat","trend","sample","evidence"]},{"label":"Protects learner privacy","terms":["aggregate","privacy","anonymous","consent","minimize","group"]}],"skills":["Data interpretation","Privacy-aware analysis","Evidence-based decisions"],"coach_note":"A strong first analysis compares a clear learning signal across groups, checks that the pattern repeats, and keeps the data aggregated."}'),
('sim-algorithmic-thinking','skill-algorithms','Study App Software Engineer','{"role":"Study App Software Engineer","level":"Starter","duration_minutes":15,"scenario":"A flashcard app has a queue of cards due for review. Cards learners often miss should return sooner, while cards they know well can wait longer.","task":"Choose a scheduling approach and describe how you would test that it is fair and useful.","options":[{"id":"priority-queue","label":"Use a priority queue keyed by due time and review difficulty, then test with small, labeled study histories."},{"id":"random-every-time","label":"Shuffle every card on every refresh and rely on learners to find the difficult ones."},{"id":"one-fixed-order","label":"Keep one fixed order for every learner, regardless of responses or due dates."}],"correct_option":"priority-queue","criteria":[{"label":"Chooses a suitable data structure","terms":["priority queue","heap","queue","priority","due time"]},{"label":"Uses learner evidence to adapt review","terms":["miss","mistake","difficulty","response","recall","review history"]},{"label":"Plans a small, observable test","terms":["test","sample","compare","expected","edge case","fair"]}],"skills":["Data structures","Algorithm design","Testing and edge cases"],"coach_note":"A priority queue makes the next due card easy to select. Good tests include equal priorities, missed cards, and learners with different histories."}'),
('sim-responsible-ai','skill-responsible-ai','AI Learning Product Reviewer','{"role":"AI Learning Product Reviewer","level":"Starter","duration_minutes":12,"scenario":"An AI tutor drafts a confident answer, but the retrieved study notes only support one part of its explanation. A community member proposes publishing it automatically after a few likes.","task":"Choose a release decision and explain what review evidence should be collected before wider use.","options":[{"id":"hold-review","label":"Keep the answer as a draft, show its supporting material, and request subject review before marking it verified."},{"id":"publish-likes","label":"Mark it verified once it receives several likes, even if the evidence is incomplete."},{"id":"train-all-data","label":"Add every learner message and upload to shared model training so the next answer improves."}],"correct_option":"hold-review","criteria":[{"label":"Separates a draft from a verified answer","terms":["draft","review","verified","evidence","source","support"]},{"label":"Uses qualified, transparent review","terms":["subject","expert","educator","audit","reviewer","trace"]},{"label":"Respects consent and data boundaries","terms":["consent","opt-in","private","permission","withdraw","privacy"]}],"skills":["AI quality assurance","Human oversight","Privacy and consent"],"coach_note":"Likes are useful feedback but not proof. Verification needs evidence, a qualified reviewer, and clear consent boundaries for private data."}'),
('sim-experiment-design','skill-experiment-design','Science Learning Experience Designer','{"role":"Science Learning Experience Designer","level":"Starter","duration_minutes":15,"scenario":"A class is exploring how light affects a plant growth model. The goal is to connect a classroom observation to a real-world idea without claiming a short activity proves a broad biological rule.","task":"Choose a fair first experiment and describe one limitation learners should report.","options":[{"id":"change-light","label":"Change light exposure while keeping plant type, water, and observation time consistent; repeat and record results."},{"id":"change-all","label":"Change light, water, soil, and plant type at once, then attribute every difference to light."},{"id":"assume-result","label":"Skip measurements and ask learners to confirm the expected result from memory."}],"correct_option":"change-light","criteria":[{"label":"Changes one main variable","terms":["variable","light","control","same","consistent","compare"]},{"label":"Records and repeats observations","terms":["measure","record","observe","repeat","data","result"]},{"label":"States a limitation or safety consideration","terms":["limitation","sample","short","uncertain","safety","supervision"]}],"skills":["Experimental design","Scientific reasoning","Communication of limitations"],"coach_note":"A fair test changes one main variable, records repeat observations, and clearly states what the small classroom sample can and cannot show."}');

