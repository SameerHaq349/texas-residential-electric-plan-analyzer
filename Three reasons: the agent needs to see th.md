Three reasons: the agent needs to see them, 

your tests need them, and committing them makes everyhting reproducible.

verified_plans.json: your answer key. 
* The pricing tests load it and check that your calculator repoduces evry plan's printed prices.
* Later, your extraction pipeline gets measured against it: for those 84 plans, did hte LLM extract the same values you verified?
* It only helps if it's in the repo, where tests and the agent can read it.
