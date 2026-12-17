# Roadmap

Use this document to collect ideas for future releases. Move shipped behavior into the [architecture guide](docs/ARCHITECTURE.md).

## Civilization mastery

### Phase 4A — Compare the same players and measure retention

Do the gaps persist when the same players contribute to both groups? Let readers switch between all picks, all players with equal weight, and the same players with equal weight. For each comparison, show how many players contributed to both groups and a paired confidence interval for the average change.

Show how often players return after a first observed win or loss. Give each cohort the same time to return. Distinguish players who switch civilizations from those we stop observing. Check how sensitive specialist share is to the history window and coverage before using it to compare player loyalty.

### Phase 4B — Track Elo progression and adjust for opponent strength

Do players climb the ladder as they learn a civilization? Follow changes in pregame Elo and compare each player’s results with their other civilizations. Account for opponent rating, overall experience, map choice, patch changes and selective retention. Check whether conclusions hold across patches and rating ranges before ranking civilizations by improvement.

### Phase 5 — Compare matchups by experience

Does a counter work for a newcomer or only for a specialist? Add an experience comparison to head-to-head results. Measure both players’ prior games with their respective civilizations. Compare estimates at similar Elo levels and on comparable maps. Show sample sizes and uncertainty, and withhold recommendations for sparse matchups.
