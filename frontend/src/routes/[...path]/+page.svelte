<script lang="ts">
  import '../../app.css';
  import ChangelogBody from '../../lib/ChangelogBody.svelte';
  import Backups from '../../lib/Backups.svelte';
  import Crest from '../../lib/Crest.svelte';
  import DiscordIcon from '../../lib/DiscordIcon.svelte';
  import GitHubIcon from '../../lib/GitHubIcon.svelte';
  import GlobeIcon from '../../lib/GlobeIcon.svelte';
  import MapPicker from '../../lib/MapPicker.svelte';
  import MatchTicker from '../../lib/MatchTicker.svelte';
  import Teammates from '../../lib/Teammates.svelte';
  import HeatMap from '../../lib/HeatMap.svelte';
  import Elo from '../../lib/Elo.svelte';
  import Duration from '../../lib/Duration.svelte';
  import { durationEdges } from '../../lib/duration';
  import DetailSummary from '../../lib/DetailSummary.svelte';
  import Highlights from '../../lib/Highlights.svelte';
  import PeriodFilter from '../../lib/PeriodFilter.svelte';
  import { periodLabel, periodTick, rangeLabel } from '../../lib/time';
  import PatchHistory from '../../lib/PatchHistory.svelte';
  import Insights from '../../lib/Insights.svelte';
  import Mastery from '../../lib/Mastery.svelte';
  import ActivityChart from '../../lib/ActivityChart.svelte';
  import Search from '../../lib/Search.svelte';
  import Presets from '../../lib/Presets.svelte';
  import PatchNews from '../../lib/PatchNews.svelte';
  import { origin, modeTitle, patchLabel, rankedQuery, selectionTitle, longDate } from '../../lib/navigation';
  import Table from '../../lib/Table.svelte';
  import { titles, label, displayName } from '../../lib/filters';
  import { navigating, page } from '$app/state';
  import { onMount } from 'svelte';
  let { data } = $props();
  let f = $derived(data.f);
  let base = $derived(data.slug ? '/tournaments/' + encodeURIComponent(data.slug) : '');
  let query = $derived(data.ranked ? rankedQuery(f) : page.url.search);
  let drill = $derived(
    data.ranked && data.page === 'maps' && data.detail ? rankedQuery(f, data.detail) : query,
  );
  let descriptions = $derived(new Map(data.site.releases.map((r) => [r.number, r.description])));
  function patchName(number: string) {
    return patchLabel(number, descriptions.get(number));
  }
  let context = $derived(data.ranked ? selectionTitle(f, descriptions.get(f.patch)) : '');
  let theme = $state('dark');
  onMount(() => {
    try {
      theme = localStorage.getItem('aoe-theme') || theme;
    } catch {
      // Storage may be disabled in a private browsing session.
    }
  });
  const links = ['civs', 'maps', 'insights'];
  let home = $derived(data.ranked && data.page === 'civs' && !data.detail);
  let teamLadder = $derived(home && f.mode.includes('team_'));
  let hasTeammates = $derived(data.teams.some((r) => r.name !== r.partner));
  let expanded = $state(false);
  let title = $derived(
    data.detail
      ? displayName(data.detail)
      : data.event && data.page === 'overview'
        ? data.event.name
        : data.page === 'overview'
          ? 'Civilizations'
          : titles[data.page],
  );
  let { title: pageTitle, description } = $derived(data.meta);
  let canonical = $derived(origin + page.url.pathname);
  const image = origin + '/social.png';
  const imageAlt = 'aoestats · Age of Empires II ranked statistics, with civilization crests';
</script>

<svelte:head>
  <title>{pageTitle}</title>
  <meta name="description" content={description} />
  <meta name="theme-color" content="#33ccff" />
  <link rel="canonical" href={canonical} />
  <meta property="og:type" content="website" />
  <meta property="og:site_name" content="aoestats" />
  <meta property="og:url" content={canonical + (data.ranked || data.event ? page.url.search : '')} />
  <meta property="og:title" content={pageTitle} />
  <meta property="og:description" content={description} />
  <meta property="og:image" content={image} />
  <meta property="og:image:type" content="image/png" />
  <meta property="og:image:width" content="1200" /><meta property="og:image:height" content="630" />
  <meta property="og:image:alt" content={imageAlt} />
  <meta name="twitter:card" content="summary_large_image" />
  <meta name="twitter:image" content={image} />
  <meta name="twitter:image:alt" content={imageAlt} />
  <meta name="twitter:title" content={pageTitle} />
  <meta name="twitter:description" content={description} />
  {#if data.demo || data.warning || ['api-info', 'tournaments'].includes(data.page) || data.slug}<meta
      name="robots"
      content="noindex"
    />{/if}
</svelte:head>
<header>
  <div class="wrap">
    <a class="brand" href={data.ranked ? '/' + query : '/'}>
      <img src="/favicon.png" width="32" height="32" alt="" />aoestats
    </a>
    <nav>
      {#each links as key}<a
          aria-current={!data.slug && data.page === key ? 'page' : undefined}
          href={'/' + (key === 'civs' ? '' : key) + (data.ranked ? query : '')}
        >
          {titles[key]}
        </a>{/each}
    </nav>
    <div class="nav-tools">
      {#if navigating.to}
        <svg class="loading" role="status" aria-label="Loading" viewBox="0 0 16 16">
          {#each Array(8) as _, i}
            <circle cx="8" cy="1.5" r="1.4" transform="rotate({i * 45} 8 8)" opacity={0.25 + i / 10} />
          {/each}
        </svg>
      {/if}
      <Search civs={data.site.civs} maps={data.site.mapOptions} query={data.ranked ? drill : ''} />
      <a
        class="coffee"
        href="https://ko-fi.com/C0C212ZC4M"
        target="_blank"
        rel="noopener noreferrer"
        title="Support aoestats on Ko-fi"
        aria-label="Buy me a coffee"
      >
        <svg
          width="16"
          height="16"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          stroke-width="1.5"
          aria-hidden="true"
        >
          <path
            d="M3.75 7.5h12.5v6.25a5 5 0 0 1-5 5h-2.5a5 5 0 0 1-5-5V7.5Zm12.5 1.75h1.5a2.75 2.75 0 0 1 0 5.5h-1.6"
            stroke-linecap="round"
            stroke-linejoin="round"
          />
          <path
            d="M10 15.6 7.7 13.3a1.55 1.55 0 0 1 2.3-2.05 1.55 1.55 0 0 1 2.3 2.05L10 15.6Z"
            fill="currentColor"
            stroke="none"
          />
        </svg>
        <span>Buy me a coffee</span>
      </a>
    </div>
  </div>
</header>
{#if home}
  <aside class="launch-banner" aria-label="aoestats launch announcement">
    <p class="wrap">
      <strong>The revamped aoestats is live!</strong> We’ll add older match data soon.
    </p>
  </aside>
{/if}
<main class="wrap">
  <div class="intro" class:home>
    {#if data.detail}<Crest name={data.detail} kind={data.page} size={76} />{/if}
    <div>
      <div class="eyebrow">
        {#if data.demo}Sample data ·
        {/if}{#if data.slug}<a href="/tournaments">Tournaments</a> /
          <a href={base + query}>{data.event.name}</a>{:else}Age of Empires II{#if data.ranked}
            <span> / </span> Ranked{/if}{/if}
        {#if data.detail}
          / <a href="{base}/{data.page}{query}">{titles[data.page]}</a>{/if}
      </div>
      <h1>{title}</h1>
    </div>
    {#if data.ranked || data.event}
      <div class="counts">
        <div class="total">
          <strong>{data.matches.toLocaleString('en-US')}</strong>
          {home ? 'filtered ' : ''}{data.matches === 1 ? 'match' : 'matches'}
        </div>
        {#if home}
          <MatchTicker initial={data.site.total} />
        {/if}
      </div>
    {/if}
  </div>
  {#if data.page === 'tournaments'}
    <div class="grid">
      {#each data.events as event}<a class="panel event" href="/tournaments/{encodeURIComponent(event.id)}">
          <small>{event.starts || 'Date pending'} · {event.location}</small>
          <h2>{event.name} →</h2>
          {#if event.prize}${event.prize.toLocaleString('en-US')} prize pool{/if}
        </a>{:else}<p>No published tournaments yet.</p>{/each}
    </div>
  {:else if data.page === 'backups'}
    <Backups weeks={data.weeks} />
  {:else if data.page === 'faq'}
    <section class="panel prose">
      <h2>How do date ranges work?</h2>
      <p>
        Reports start on the last 90 days through today, grouped by week. Choose other dates under By date or
        switch to By patch for a single release. Both dates include the full UTC day a match started. Weeks
        begin on the first selected date. Months, quarters and years follow the calendar. The first and last
        periods include only the dates you selected. Rank changes compare the final two periods.
      </p>
      <h2>Which patch is live?</h2>
      {#if data.site.releases.length}<PatchNews releases={data.site.releases.slice(0, 3)} full />
        {#if data.site.releases.length > 3}
          <details class="older">
            <summary>Earlier patches ({data.site.releases.length - 3})</summary><PatchNews
              releases={data.site.releases.slice(3)}
              full
              older
            />
          </details>
        {/if}{:else}<p>No releases have been linked to the collected matches yet.</p>{/if}
      <h2>Where does the data come from?</h2>
      <p>
        We collect ranked match results from Relic. See the <a
          href="https://librematch.github.io/wiki/rlink/"
        >
          LibreMatch endpoint guide
        </a>
        or <a href="/backups">download weekly Parquet files</a>. Controller modes use the controller-only
        ladders.
      </p>
      <h2>How do Elo ranges work?</h2>
      <p>
        We use the average player Elo before each match. “Elo above” excludes matches at or below that rating.
        “Up to” includes matches at that rating and excludes higher ones. Quick Elo presets use the same
        boundaries.
      </p>
      <h2>Which games count?</h2>
      <p>
        Ranked games last 5 to 180 in-game minutes. One-on-one mirrors are excluded by default. Pick rate is
        the share of recorded player selections in that group. Win rate counts winning selections. Team games
        can have several picks per game.
      </p>
      <h2>How do I read head-to-head results?</h2>
      <p>
        Each row shows the win rate against the civilization in each column. Each opposing player counts once
        per selection, so a team game contributes several pairings. A dash means there are no pairings. Choose
        All civilizations to see the full matrix.
      </p>
      <h2 id="mastery">What does civilization mastery measure?</h2>
      <p>
        We group ranked 1v1 Random Map picks by the number of earlier games we recorded for that player and
        civilization. Zero means the first game we saw. We may have missed earlier games. We count eligible
        mirrors and games on other maps, at other ratings and on previous public patches toward experience.
        Filters only change which results we display. We combine Elo splits within the selected range.
      </p>
      <p>
        We refresh daily and skip picks without a known player, civilization, result or start time. Each point
        needs at least 200 picks from 50 players. The overall line includes all eligible picks in the
        snapshot, even when we hide a point. A mirror can contribute two picks. We group results by player to
        estimate the 95% intervals because players can appear repeatedly. For gaps we also account for players
        in both groups. A neutral gap means its interval includes zero. A colored gap alone can’t establish
        that practice caused the difference.
      </p>
      <p>
        We group picks by 0, 1–20, 21–50 and more than 50 prior games. The leaderboard requires enough data
        for the first two groups. The chart fixes first-game win rate on the horizontal axis. Each crest shows
        1–20 win rate. A trail connects it to a diamond at the 21–50 win rate when that group qualifies. Only
        the table and civilization page show 50+ results. Select a civilization to isolate its trail. A dash
        means the group has too few picks or players. Each gap subtracts first-game win rate from that group’s
        win rate, in percentage points. The 1–20 share is the percentage of that civilization’s picks in the
        1–20 group. Players who win may keep playing the civilization. The gap cannot tell you how much
        practice will improve your results.
      </p>
      <h2 id="specialist">What makes a civilization specialist?</h2>
      <p>
        Before each pick, we look back 90 days at the player’s ranked 1v1 Random Map games. We need at least
        20 earlier eligible games across all civilizations. If the player used the chosen civilization in at
        least 50% of them, we count this pick as a specialist pick. For example, 10 Britons games out of 20
        qualify. Playing Britons 100 times out of 1,000 doesn’t. This measures how often a player chooses a
        civilization. It says nothing about how good they are with it.
      </p>
      <p>
        We include earlier mirrors and games on other maps, at other ratings and on other public patches. We
        exclude the current game and any simultaneous starts. We can only count games we observed.
      </p>
      <p>
        <strong>Specialist share</strong> is the percentage of a civilization’s classifiable picks in your
        selection that came from specialists. Each pick counts once. We leave picks with too little history
        out of both counts. <strong>Coverage</strong> tells you what fraction of all picks we could classify. For
        example, if we could classify 400 of 1,000 picks and 100 qualified as specialist picks, coverage is 40%
        and specialist share is 25%. We show the share once we can classify at least 200 picks from 50 distinct
        players.
      </p>
      <h2 id="synergy">How do team synergies work?</h2>
      <p>
        We count each distinct pair of civilizations once per team, even if two teammates pick the same civ.
        We compare 2v2, 3v3 and 4v4 separately using your filters. For each civ we calculate its win rate on
        teams without the other civ. If either civ never played apart, we show a dash for expected win rate
        and synergy.
      </p>
      <p>
        We start at 50% and add each civ’s difference from 50% when apart. For example, if two civs win 53%
        and 52% apart, we expect them to win 55% together. We keep the expected win rate between 0% and 100%.
        If they win 58% together, their synergy is +3 percentage points (pp).
      </p>
      <p>
        The ± value gives an approximate 95% margin based on all three win rates. We use neutral colors when
        the interval includes zero. For example, +3 ±4 pp spans −1 to +7 pp. Teams can share a match and
        players can appear repeatedly, so the margin may understate uncertainty. Map preferences, player skill
        and other teammates can also explain the difference.
      </p>
      <h2 id="confidence">What does the 95% confidence interval mean?</h2>
      <p>
        In Win rate by Elo, the dot is the observed win rate. The line shows a range of plausible win rates. A
        wider line means more uncertainty, often because fewer games were played.
      </p>
      <p>
        We use the <a href="https://www.itl.nist.gov/div898/handbook/prc/section2/prc241.htm">
          Wilson score method
        </a>. For example, 50 wins in 100 picks gives a win rate of 50% and a 95% confidence interval of about
        40.4% to 59.6%. If we repeated the sampling many times with independent picks, about 95% of the
        intervals would contain the true win rate. Teammates share outcomes and players can appear more than
        once, so the chart may understate uncertainty.
      </p>
      <h2>Why does a civilization say Unknown?</h2>
      <p>We keep the original ID until we can match it to a name. Earlier games update automatically.</p>
    </section>
  {:else if data.page === 'api-info'}
    <section class="panel prose">
      <h2>Ranked statistics</h2>
      <p>
        GET <a data-sveltekit-reload href="/api/stats?min=800&cuts=1200,1600">
          /api/stats?min=800&amp;cuts=1200,1600
        </a>
      </p>
      <p>
        Use mode, map, min, max and mirrors. Choose a patch or supply both from and to as inclusive UTC dates
        (YYYY-MM-DD). Without either, the response covers the last 90 days through today. The optional
        interval accepts week (default), month, quarter or year. The API also accepts optional cuts. The
        response includes match count, applied filters and rows by civilization and map. Buckets start at
        zero.
      </p>
    </section>
  {:else if data.page === 'changelog'}
    {#each data.changes as item}<section class="panel prose">
        <small>{item.released}</small>
        <ChangelogBody html={item.html} />
      </section>{:else}<p>No changes published.</p>{/each}
  {:else}
    {#key page.url.pathname + query}
      {#if data.ranked}
        <form class="panel filters" class:expanded>
          <button
            type="button"
            class="mobile-filter"
            aria-expanded={expanded}
            onclick={() => (expanded = !expanded)}
          >
            <span>{context}</span>
            <b>{expanded ? 'Hide filters −' : 'Filters +'}</b>
          </button>
          <label>
            Mode<select name="mode">
              {#each data.modes as mode}<option value={mode} selected={f.mode === mode}>
                  {modeTitle(mode)}
                </option>{/each}
            </select>
          </label>
          <PeriodFilter
            patch={f.patch}
            patches={data.patches}
            range={f.range}
            rolling={f.rolling}
            {patchName}
          />
          {#if f.cuts.length}<input type="hidden" name="cuts" value={f.cuts.join(',')} />{/if}
          <label>
            Elo above<input
              name="min"
              type="number"
              min="0"
              placeholder="Any"
              value={page.url.searchParams.get('min') ?? ''}
            />
          </label>
          <label>
            Up to<input
              name="max"
              type="number"
              min="0"
              placeholder="Any"
              value={page.url.searchParams.get('max') ?? ''}
            />
          </label>
          <label class="check"><input type="checkbox" name="mirrors" checked={f.mirrors} /> Mirrors</label>
          {#if data.mapOptions.length}<MapPicker maps={data.mapOptions} value={f.map} />{/if}
          <button class="apply">Apply</button><a href={page.url.pathname}>Reset</a>
          <Presets min={f.min} max={f.max} cuts={f.cuts} />
        </form>
      {:else}
        <div class="bar tabs">
          <nav>
            {#each ['overview', 'civs', 'maps', 'players'] as tab}<a
                aria-current={data.page === tab ? 'page' : undefined}
                href={base + (tab === 'overview' ? '' : '/' + tab) + query}
              >
                {titles[tab]}
              </a>{/each}
          </nav>
          <form>
            <select name="stage" aria-label="Tournament stage">
              {#each data.event.main ? ['', 'qualifiers', 'main_event', 'group', 'knockout'] : ['qualifiers'] as stage}<option
                  value={stage}
                  selected={f.stage === stage}
                >
                  {label(stage) || 'All stages'}
                </option>{/each}
            </select> <button class="apply">Apply</button>
          </form>
        </div>
      {/if}
      {#if data.ranked && !data.warning && (f.range || data.site.releases.length || (data.matches > 0 && data.matches < 100))}
        <div class="notice">
          {#if f.range}<span class="dates">
              <b>{rangeLabel(f.range)}</b> UTC · by {f.range.interval}
            </span>{/if}
          {#if !f.range || f.rolling}<PatchNews releases={data.site.releases} selected={f.patch} />{/if}
          {#if data.matches > 0 && data.matches < 100}<span>
              Small sample · Fewer than 100 games. Results may change quickly.
            </span>{/if}
        </div>
      {/if}
      {#if !data.warning && data.matches}
        {#if data.detailStats}<DetailSummary stats={data.detailStats} detail={data.detail} />{/if}
        {#if data.ranked && data.page === 'civs'}
          <Highlights rows={data.rows} {query} detail={data.detail} />
          {#if home}
            <div class="jump">
              <a href="#rankings">Civilization rankings</a><a href="#matchups">Head-to-head ↓</a>
              {#if teamLadder}<a href="#synergies">Team synergies ↓</a>{/if}
              <a href="/maps{query}">All maps →</a>
            </div>
          {/if}
        {/if}
        {#if data.mapPicks.length}
          <div class="jump">
            <a href="#rankings">Map rankings</a><a href="#map-matrix">Civilizations by map ↓</a>
          </div>
        {/if}
        {#if data.detail && hasTeammates}
          <div class="jump"><a href="#history">History</a><a href="#synergies">Team synergies ↓</a></div>
        {/if}
        {#if data.mastery}
          <div class="jump">
            {#if data.detail}<a href="#history">History</a>{/if}
            <a href="#mastery">Civilization mastery ↓</a>
            {#if data.activity}<a href="#activity">Game activity ↓</a>{/if}
          </div>
        {/if}
        {#if data.rows.patches}
          <PatchHistory
            calendar={f.range
              ? data.periods.map((number, i) => ({
                  number,
                  released: null,
                  tick: periodTick(number, f.range!.interval),
                  label: periodLabel(data.periods, i, f.range!.to),
                }))
              : data.history.map((p) => ({ ...p, label: patchName(p.number) }))}
            interval={f.range?.interval}
            rows={data.rows.patches}
            cuts={f.cuts}
            patch={f.patch}
          />
        {/if}
        {#if data.rows.duration}<div class:charts={!!data.rows.rating}>
            <Duration
              rows={data.rows.duration}
              cuts={f.cuts}
              edges={durationEdges(data.page, f.mode)}
              showRate={data.page === 'civs'}
            />{#if data.rows.rating}<Elo rows={data.rows.rating} cuts={data.eloBands} />{/if}
          </div>{/if}
      {/if}
      {#if data.page === 'insights' && !data.warning && data.matches}<Insights
          rows={data.trends}
          totals={data.rows.civs}
          patches={data.patches}
          periods={data.periods}
          range={f.range}
          patchLabel={patchName}
          patch={f.patch}
          cuts={f.cuts}
          {query}
        />{/if}
      {#if data.mastery && data.matches}
        {#key query + data.detail}
          <Mastery {...data.mastery} detail={data.detail} {query} />
        {/key}
      {/if}
      {#if data.drafts.length}
        <section class="panel">
          <div class="bar"><h2>Draft results</h2></div>
          <table>
            <thead><tr><th>Name</th><th>Picks</th><th>First picks</th><th>Bans</th></tr></thead><tbody>
              {#each data.drafts as item}<tr>
                  <td>
                    <div class="entity"><Crest name={item.name} kind={data.page} />{label(item.name)}</div>
                  </td><td>{item.picks}</td><td>{item.first_picks}</td><td>
                    {item.bans}
                  </td>
                </tr>{/each}
            </tbody>
          </table>
        </section>
      {/if}
      {#if data.warning}<p role="alert">{data.warning}</p>
      {:else if !data.matches}<p>No matches for this selection.</p>
      {:else if data.page !== 'insights'}
        {@const compact = data.page === 'overview' && !f.cuts.length}
        {#if data.detail && data.teams.length}
          {#key query + data.detail}
            <Teammates teams={data.teams} detail={data.detail} {query} cuts={f.cuts} />
          {/key}
        {/if}
        <div id="rankings" class:grid={compact || !!data.detail}>
          {#each Object.entries(data.rows)
            .filter(([k]) => k !== 'patches' && k !== 'duration' && k !== 'rating' && (!home || k === 'civs'))
            .sort(([a], [b]) => Number(b === 'opponent') - Number(a === 'opponent')) as [kind, rows]}
            <Table
              {kind}
              {rows}
              {base}
              query={drill}
              cuts={data.ranked ? f.cuts : []}
              detail={data.detail}
              {compact}
              collapsible={home || (data.ranked && data.page === 'maps' && !data.detail)}
            />
          {/each}
        </div>
        {#key query}
          {#if home}
            <HeatMap pairs={data.pairs} rows={data.rows.civs} {query} cuts={f.cuts} />
            {#if hasTeammates}
              <HeatMap teams={data.teams} rows={data.rows.civs} {query} cuts={f.cuts} />
            {:else if teamLadder}
              <section class="panel" id="synergies">
                <h2>Team synergies</h2>
                <p>No teams paired different civilizations for these filters.</p>
              </section>
            {/if}
          {:else if data.mapPicks.length}
            <HeatMap maps={data.mapPicks} rows={data.rows.maps} {query} cuts={f.cuts} />
          {/if}
        {/key}
        {#if data.series.length}
          <section class="panel">
            <div class="bar"><h2>Match results</h2></div>
            {#each data.series as game}<div class="match">
                <span>{label(game.stage)} · {game.series}</span><b>{game.winners}</b> vs {game.losers}
                <small>{label(game.map)}</small>
              </div>{/each}
          </section>
        {/if}
      {/if}
    {/key}
    {#if data.activity}
      <section class="activity" id="activity" aria-label="Game activity">
        <h2>Game activity</h2>
        <p>All modes · Page filters don’t apply · Start times in UTC · Today is incomplete</p>
        <div class="grid">
          <ActivityChart counts={data.activity.hours} today={data.activity.today} />
          <ActivityChart
            counts={data.activity.days}
            start={data.activity.start}
            today={data.activity.today}
          />
        </div>
      </section>
    {/if}
  {/if}
</main>
<footer class="wrap">
  {#each ['faq', 'changelog', 'backups'] as key}<a href={'/' + key}>{titles[key]}</a>{/each}
  <div class="theme">
    Theme <select
      aria-label="Theme"
      bind:value={theme}
      onchange={(e) => {
        try {
          localStorage.setItem('aoe-theme', e.currentTarget.value);
        } catch {
          // Keep the selected theme for this page even without persistence.
        }
        window.dispatchEvent(new CustomEvent('aoe-theme', { detail: e.currentTarget.value }));
      }}
    >
      <option value="system">System</option><option value="light">Light</option><option value="dark">
        Dark
      </option>
    </select>
  </div>
  <div class="health">
    {#if !home}<span>
        <strong>{data.site.total.toLocaleString('en-US')}</strong> matches in database
      </span>{/if}
    {#if data.site.updated}<span>
        Stats updated <time datetime={data.site.updated}>
          {longDate(data.site.updated)} · {data.site.updated.slice(11, 16)} UTC
        </time>
      </span>{/if}
  </div>
  <div class="feedback">
    Created by
    <a href="https://jerbot.games" target="_blank" rel="noopener noreferrer">jerbot <GlobeIcon /></a>
  </div>
  <div class="feedback">
    Have questions? Feature requests?
    <a href="https://discord.gg/KsnQCD8qYV" target="_blank" rel="noopener noreferrer">
      Join our Discord server! <DiscordIcon />
    </a>
    <a href="https://github.com/jerkeeler/aoestats-next" target="_blank" rel="noopener noreferrer">
      View on GitHub <GitHubIcon />
    </a>
  </div>
  <div class="credits">
    Age of Empires II: Definitive Edition © Microsoft Corporation. aoestats uses assets under the
    <a href="https://www.xbox.com/en-us/developers/rules">Microsoft Game Content Usage Rules</a> and is
    independent of Microsoft. Match results from <a href="https://www.ageofempires.com/">Relic</a>. Tournament
    material from <a href="https://liquipedia.net/ageofempires/Main_Page">Liquipedia</a> under
    <a href="https://creativecommons.org/licenses/by-sa/3.0/us/">CC BY-SA 3.0</a>.
  </div>
</footer>

<style>
  .activity p {
    color: var(--ink-2);
    margin: 5px 0 16px;
    font-size: 14px;
  }

  .counts {
    display: flex;
    align-items: center;
    white-space: nowrap;
  }
  .home .total {
    padding-right: clamp(16px, 2vw, 28px);
    margin-right: clamp(16px, 2vw, 28px);
    border-right: 1px solid var(--line);
  }
  @media (max-width: 650px) {
    .intro.home {
      flex-wrap: wrap;
      gap: 14px;
    }
    .home .counts {
      width: 100%;
      display: grid;
      grid-template-columns: 1fr 1fr;
    }
    .home .total {
      margin: 0;
      text-align: left;
    }
  }
  .launch-banner {
    padding-block: 8px;
    background: color-mix(in oklab, var(--accent) 12%, var(--surface));
    color: var(--ink-2);
    font-size: 14px;
    text-align: center;
    text-wrap: balance;
  }
  .launch-banner strong {
    color: var(--ink);
    font-weight: 600;
  }
  .nav-tools {
    display: flex;
    align-items: center;
    gap: 12px;
    margin-left: auto;
  }
  .coffee {
    display: flex;
    align-self: stretch;
    align-items: center;
    gap: 6px;
    padding-inline: 11px;
    border: 1px solid rgb(var(--c-accent) / 0.4);
    border-radius: 8px;
    color: var(--ink);
    font-size: 14px;
    white-space: nowrap;
  }
  .coffee svg {
    color: var(--accent);
  }
  .coffee:hover {
    border-color: var(--accent);
    text-decoration: none;
  }
  @media (max-width: 480px) {
    .nav-tools {
      gap: 6px;
    }
    .coffee span {
      display: none;
    }
  }
  .loading {
    width: 16px;
    height: 16px;
    fill: var(--muted);
    animation: turn 1s linear infinite;
  }
  @keyframes turn {
    to {
      transform: rotate(360deg);
    }
  }
  @media (prefers-reduced-motion: reduce) {
    .loading {
      animation: none;
    }
  }

  .older summary {
    cursor: pointer;
    color: var(--accent);
    padding-block: 12px;
  }
  .notice,
  .health {
    display: flex;
    flex-wrap: wrap;
    gap: 6px 20px;
    align-items: center;
    justify-content: space-between;
  }
  .notice {
    margin: -5px 0 18px;
  }
  .notice span {
    color: var(--ink-2);
    font-size: 13px;
  }
  .notice .dates {
    color: var(--muted);
  }
  .notice .dates b {
    font-weight: 500;
    color: var(--ink-2);
  }
  .health,
  .feedback,
  .credits {
    width: 100%;
    color: var(--muted);
    font-size: 13px;
  }
  .health strong,
  .health time {
    color: var(--ink-2);
    font-family: 'IBM Plex Mono', monospace;
  }
  .feedback {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 6px 12px;
  }
  .feedback a {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    color: var(--accent);
  }
  .credits {
    font-size: 12px;
    line-height: 1.7;
    max-width: 100%;
  }
  .credits a {
    white-space: normal;
    text-decoration: underline;
    text-underline-offset: 3px;
  }
  .mobile-filter span {
    text-align: left;
    max-width: 72%;
  }
  .mobile-filter b {
    flex: none;
  }
</style>
