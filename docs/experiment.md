# When is an ontology worth building?

Written on 23 December 2026, before any run of this version of the test.

## The question

A model can write a clear handbook, so "clear rules help" says nothing about ontologies. The question is where a good handbook stops being enough, and whether ordinary database code would do the same job as the ontology.

## Three rivals with the same rules

| Setup | How the rules reach the agent | Who applies them |
|---|---|---|
| B Handbook | Searchable prose | The agent, every time |
| E Database code | Documented SQL views | Views apply part of them, in advance |
| D Ontology | Concepts, a graph and checks | The inference engine applies part of them, in advance |

All three also get the raw database, the same model (claude-haiku-5-5), effort (medium), prompt and limits. E and D work out the same facts in advance, have the same step-by-step guides, and can both check records for faults. Final answers are never stored in either.

## Three conditions

1. **base**: today's company, 30 rules.
2. **scale**: about 300 rules. The new ones belong to other departments, use overlapping words and come with their own tables.
3. **ambiguity**: other teams have their own meanings for terms such as customer, affected, major incident and uptime. Each question names the team whose meanings apply.

## Questions

24 locked questions, two from each of 12 families: numbers 1 and 2 of each. Number 0 is for practice. Number 3 is not used. The base and scale conditions ask exactly the same questions. In the ambiguity condition the same questions name a team, and half name a team whose meanings change the working, so some answers change.

## What would count as what

- **D beats both B and E** as a condition gets harder: evidence for an ontology in that circumstance.
- **D and E both beat B**: the value is in working facts out in advance, not in the ontology.
- **B holds up**: a handbook is enough at this size.

Compared on accuracy first, then cost, time and steps. Differences are paired by question, and intervals resample whole families. With 24 questions only gaps of roughly 25 points or more will be convincing, so smaller ones are reported as "no clear difference".

## Rules we hold ourselves to

- No rule text, question or tool is changed after the main runs start. Practice questions only are used for finding faults.
- A fault found in practice is fixed for every setup alike.
- A run that gives up, refuses or is cut off counts as not right. Runs our own plumbing broke are rerun.
- Total spend on the project stays under $25.

## What this does not test

One set of meanings shared by many systems and tools, the effort of building and maintaining each version, or other models.
