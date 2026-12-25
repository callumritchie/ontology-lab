# What I learned about ontologies

## What one is

A few text files that say what a company's words mean, in a form a computer can apply. Ours defines 62 types of thing, 85 links and attributes, and the rules that connect them. One real entry:

```turtle
mp:AccountManagementCustomer owl:equivalentClass mp:LiveCustomer .
```

In English: when Account Management says "customer", it means a live customer.

## Why it matters

An agent can read your data, but it can't know what your company means by it. Marlpit, our invented company, has 154 accounts. The company rule counts 136 customers, Account Management 125 and Finance 104. All three are right. None of the numbers is in the database.

## How one is made

1. **Write down the types of thing and how they link.** A customer has a subscription, a subscription is for a product, a product includes features.
2. **Write the rules.** "A service goes down with anything it depends on."
3. **Map it to the data.** A short file says which column feeds which idea.
4. **Let the computer work out what follows.** One recorded failure becomes 2 services down, 6 features hit and 38 customers affected. Nobody typed those in.
5. **Check it.** We compared the results with separate Python code that doesn’t use the ontology.

Leave a rule out and nothing looks broken. The list of 38 customers just quietly becomes 34, or 27.

## Did it help?

We gave three agents the same 24 questions and the same database. Only the form of the rules differed: a written document, database code, or the ontology.

**It depends on the situation, and no approach clearly won.**

| Situation | Written document | Database code | Ontology |
|---|---|---|---|
| A few rules | 79% | 79% | 75% |
| Hundreds of rules | 65% | 83% | 75% |
| Teams use words differently | 71% | 81% | 83% |
| Many separate systems | not tested | not tested | not tested |

With only 24 questions, gaps this size could be luck. Overall, database code scored about the same as the ontology, for about a third of the cost. I'd still settle the meanings once and write them down. That part is judgement: every agent had the rules in some form, so we never tested going without.

Having the meanings wasn't enough either. The ontology's agent sometimes wrote its own database query and ignored a definition it had been given.

## When I'd use each

| Use | When | Basis |
|---|---|---|
| A written document | A few dozen rules that people also need to read | Tested: level with the best at 30 rules |
| Database code | One database, and a team that writes SQL | Tested: no clear difference from the ontology, and cheapest |
| An ontology | Many systems and teams that must share the same meanings | Judgement: our test didn't cover this |

## One live question

I asked all three: "Which customers have an agreement ending in the next 90 days?" They said 9, 3 and 11. Checking against the data showed three different reasons:

- **A slip.** The written document's agent overlooked two customers whose agreements end on 31 December.
- **A definition not used.** The database code's agent left out six pilots because they carry no commitments. The written document lists a pilot as a kind of agreement, and so does the ontology.
- **A real gap.** Nobody had written down whether "in the next 90 days" includes an agreement ending today. Two agents counted it and one didn't.

The ontology's agent followed the written definitions and found all 11. That is one question, not evidence that it does better: across the full test, no approach clearly won. But only the last reason needs a person to decide something. The app shows the recording at `#/explore/ask/815ac0fa9404`.

## What I'd test next

The case we couldn't test: two or three separate systems that use the same word differently, and a meaning that changes halfway through. That is where one shared set of meanings should beat rules copied into each system.
