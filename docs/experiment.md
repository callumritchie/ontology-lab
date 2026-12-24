# When is an ontology worth building?

Written on 23 December 2026, before any run of this version of the test. Revised the same day after 54 practice runs and an independent review, and before any locked question was run. The changes are listed at the end.

## The question

A model can write a clear handbook, so "clear rules help" says nothing about ontologies. The question is where a good handbook stops being enough, and whether ordinary database code would do the same job as the ontology.

## Three rivals with the same rules

| Setup | How the rules reach the agent | Who applies them |
|---|---|---|
| B Handbook | Searchable prose | The agent, every time |
| E Database code | Documented SQL views | Views apply part of them, in advance |
| D Ontology | Concepts, a graph and checks | The inference engine applies part of them, in advance |

All three also get the raw database, the same model (claude-haiku-5-5), effort (medium), prompt and limits. E and D work out the same facts in advance, checked fact for fact, and the same step-by-step guides. Both can both check records for faults. Final answers are never stored in either.

## Three conditions

1. **base**: today's company, 30 rules.
2. **scale**: about 300 rules. The new ones belong to other departments, use overlapping words and come with their own tables.
3. **ambiguity**: other teams have their own meanings for terms such as customer, affected, major incident and uptime. Each question names the team whose meanings apply.

## Questions

24 locked questions, two from each of 12 families: numbers 1 and 2 of each. Number 0 is for practice. Number 3 is not used. The base and scale conditions ask exactly the same questions. In the ambiguity condition the same questions name a team, and half name a team whose meanings change the working, so 11 of the 24 answers change. Five of the twelve team meanings are worked out in advance in both D and E. The other seven are written definitions in all three, so this condition mostly tests whether the agent finds and applies the right team's meaning.

Every question is asked once in every setup and condition (216 runs). The first question of each family is then asked a second time everywhere (108 more). Repeats of a question are averaged, not counted as extra questions.

## What would count as what

- **D beats both B and E** as a condition gets harder: evidence for an ontology in that circumstance.
- **D and E both beat B**: the value is in what those two share (facts worked out in advance, fault checks and a search over named concepts), not in the ontology as such. The test can't say which of the three matters most.
- **B is not clearly behind**: no evidence at this size that a handbook falls short. That isn't proof that it is just as good.

Compared on accuracy first, then cost, time and steps. Differences are paired by question, and intervals resample whole families. A gap counts as clear only when its interval excludes zero and a sign test gives p below 0.05. With 24 questions that takes a gap of about 25 points, and more if the wins are split. There are nine such comparisons, so one clear gap on its own could still be luck. Conditions are compared by how far each score and gap moves from the base condition.

## Rules we hold ourselves to

- No rule text, question or tool is changed after the main runs start. Practice questions only are used for finding faults.
- A fault found in practice is fixed for every setup alike.
- A run that gives up, refuses or is cut off counts as not right. Runs our own plumbing broke are rerun.
- Total spend on the project stays under $25.

## What this does not test

One set of meanings shared by many systems and tools, the effort of building and maintaining each version, or other models.

## Changes after practice and review

- Graph results now print record names that work when pasted back into a query. Before, they failed, which cost the ontology setup steps.
- Two shortcuts were taken out of the views, because the ontology had no equivalent: how many steps up a parent agreement sits, and incident length.
- Fault checks can list every faulty record in both D and E.
- Handbook search gives extra weight to titles and bold terms, as the other two searches do to names.
- Product's definition of uptime now says which workspaces' regions count. One practice miss came from a fair second reading.
- Which question in each pair names a team was rearranged, to avoid one that nearly every customer satisfies and one that repeated a practice answer.
- The uptime rule now says the highest-region choice is made for each incident, in all three formats.
- The answer form now says where IDs go when the question asks which ones can't be determined.
- Known weak spots, left in: fees1 has the same answer under both teams' meanings, and major2 can be answered correctly while ignoring what customers are entitled to.

## Change during the main test

- The plan was to ask every question twice. After two of six batches each run was costing about 40% more than in practice, so the budget would have cut off only the last condition's repeats. The repeats were halved evenly instead. This was decided from cost alone, before looking at any scores.

## Results

324 runs, on 23 December 2026. Share of the 24 questions answered exactly right, with repeats averaged:

| Setup | 30 rules | About 300 rules | Team meanings | Average cost | Typical time |
|---|---|---|---|---|---|
| B Handbook | 79% | 65% | 71% | 2.6¢ | 105 to 111s |
| E Database code | 79% | 83% | 81% | 1.5¢ | 58 to 62s |
| D Ontology | 75% | 75% | 83% | 4.3¢ | 100 to 119s |

**None of the nine comparisons met the rule for a clear gap.** Against "what would count as what":

- The ontology never clearly beat both rivals. The test gives no evidence for an ontology over database code on one database.
- The handbook was not clearly behind. The nearest thing to a signal is about 300 rules, where it fell 15 points (interval 2 to 29) and trailed database code by 19 (interval 2 to 33). The sign test for that gap gave p = 0.18, so it fails our rule. It is a hint worth testing, not a finding.
- Database code cost about a third as much as the ontology and took about half as long.

### Read with care

- One handbook miss, in all three conditions, came from adding one customer's fees wrongly, not from misreading a rule. The marking stands. Without that slip the handbook would score about 4 points higher each time.
- Hardly any run was right when asked which customers' uptime can't be determined: 2 of 27.
- Typical time is the median. Some runs sat through the laptop sleeping, two of them for over nine hours, so average times are meaningless.
- The model was small (Claude Haiku 5.5), the company is invented, and we wrote all three versions of the rules ourselves.
