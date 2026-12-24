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

We gave three agents the same 24 questions and the same database. Only the form of the rules differed: a written handbook, database code, or the ontology.

**No approach clearly won.** Database code matched the ontology for about a third of the cost. What seems to matter is settling the meanings once and working out what follows in advance. An ontology is one way to do that, not the only one.

Having the meanings wasn't enough either. The ontology's agent sometimes wrote its own database query and ignored a definition it had been given.

## When I'd use each

| Use | When | Basis |
|---|---|---|
| A handbook | A few dozen rules that people also need to read | Tested: level with the best at 30 rules |
| Database code | One database, and a team that writes SQL | Tested: as good as the ontology, and cheapest |
| An ontology | Many systems and teams that must share the same meanings | Judgement: our test didn't cover this |

## The moment it clicked

I asked all three live: "Which customers have an agreement ending in the next 90 days?" They said 9, 3 and 11. Nobody had written down whether a pilot counts as an agreement, or whether "ending today" counts as ending. No amount of data or intelligence settles that. Someone has to decide, and write it down where the agent will use it.

## What I'd test next

The case we couldn't test: two or three separate systems that use the same word differently, and a meaning that changes halfway through. That is where one shared set of meanings should beat rules copied into each system.
