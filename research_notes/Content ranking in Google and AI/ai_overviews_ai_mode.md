# Google AI Overviews and AI Mode: what gets shown and cited (2024-2026)

Research date: 2026-12-10. Every figure below comes from vendor or academic studies with different methods. They show correlation unless marked otherwise. Vendor studies (Ahrefs, BrightEdge, Semrush, seoClarity, SE Ranking, Seer) were not independently audited.

## 1. What Google officially says (Search Central, I/O 2025, query fan-out, snippet controls)

### Takeaway
Google says AI Overviews and AI Mode run on its core ranking systems (RAG/"grounding" plus query fan-out). No special markup, schema, llms.txt or "AI rewrite" is needed. A page only has to be indexed and eligible to show a snippet. `nosnippet`, `max-snippet` and `data-nosnippet` are the official controls. `nosnippet` stops a page being used as direct input to AIO/AI Mode, and `max-snippet` limits how much of it can be used.

### Cited Findings
- Google's guide "Optimizing for generative AI features" says these features are "rooted in our core Search ranking and quality systems". Google treats "AEO"/"GEO" as SEO and tells site owners to judge third-party AEO/GEO services with its usual advice about SEO vendors. The live page had no visible last-updated date. It mentions Universal Commerce Protocol and Business Agent, so it is a 2026 revision. — [Google Search Central: AI features](https://developers.google.com/search/docs/appearance/ai-features)
- Mechanism: core ranking systems retrieve relevant, current pages from the index (retrieval-augmented generation, "grounding"). The model reviews them, writes a response, and shows clickable supporting links. Query fan-out means the model "generates several related queries". Google's example is a lawn-weed question fanning out to herbicides, chemical-free removal and weed prevention. — [Google Search Central: AI features](https://developers.google.com/search/docs/appearance/ai-features)
- Eligibility: the page must be indexed and "eligible to appear in Google Search with a snippet". Meeting the requirements does not guarantee crawling, indexing or serving. Content must be publicly accessible and crawlable. — [Google Search Central: AI features](https://developers.google.com/search/docs/appearance/ai-features)
- Markup: no special markup or schema.org type is required. llms.txt, AI text files and Markdown copies are not used by Google Search and neither help nor hurt. Structured data is still worth using for rich results. — [Google Search Central: AI features](https://developers.google.com/search/docs/appearance/ai-features)
- Things Google says you can ignore: chunking content into small pieces ("no ideal page length"), rewriting content specifically for AI, chasing inauthentic mentions, and treating structured data as a requirement. — [Google Search Central: AI features](https://developers.google.com/search/docs/appearance/ai-features)
- Recommended practices:
  - Offer a unique point of view and first-hand or expert insight. Avoid "commodity" content.
  - Keep facts accurate and current.
  - Use clear paragraphs, sections and headings.
  - Support text with good images and video.
  - Don't mass-produce pages for query variations (scaled content abuse).
  - Make sure JavaScript content isn't blocked.
  - Provide good page experience and clear main content.
  - Reduce duplicate content.
  - Use Merchant Center and Business Profile for products and local businesses.
  — [Google Search Central: AI features](https://developers.google.com/search/docs/appearance/ai-features)
- Search Console reporting: the guide describes a "Generative AI performance report", an Insights report that groups the queries that led to AI-feature appearances, and "impression share", meaning how often AI responses for a query group linked to your site. You can also add YouTube, Instagram, TikTok and X properties. — [Google Search Central: AI features](https://developers.google.com/search/docs/appearance/ai-features)
- Robots meta tag documentation:
  - `nosnippet` applies to "web search, Google Images, Discover, AI Overviews, AI Mode" and "will also prevent the content from being used as a direct input for AI Overviews and AI Mode".
  - `max-snippet` "will also limit how much of the content may be used as a direct input for AI Overviews and AI Mode", except where "a publisher has separately granted permission". `max-snippet:0` equals `nosnippet`.
  - `data-nosnippet` excludes marked HTML sections from snippets.
  — [Google: Robots meta tag spec](https://developers.google.com/search/docs/crawling-indexing/robots-meta-tag)
- If a page has both `nosnippet` and `data-nosnippet`, `nosnippet` wins. A low `max-snippet` does not guarantee that featured snippets are suppressed. — [Google: Featured snippets](https://developers.google.com/search/docs/appearance/featured-snippets)
- At I/O in May 2025, AI Mode began rolling out to everyone in the US. Google says it uses "query fan-out technique, breaking down your question into subtopics and issuing a multitude of queries simultaneously". Deep Search takes the same technique "to the next level", can issue "hundreds of searches" and produces a fully cited report. — [Google blog, I/O 2025: AI in Search](https://blog.google/products/search/google-search-ai-mode-update/)

### Inferences
- A content tool should not market "AIO schema" or llms.txt as ranking levers. Google explicitly says they have no Search effect.
- Snippet eligibility is a hard technical gate the tool can check: the page is indexable, has no `nosnippet`, and has no very low `max-snippet`. Content inside `data-nosnippet` cannot be quoted.
- "Organize with clear headings and paragraphs" is Google's only formatting advice. More specific formatting rules (answer-first, lists) are industry heuristics, not official guidance.

### Gaps
- Google gives no ranking factors that are specific to AI-feature citation, and no official threshold for snippet length.
- I did not verify whether the Google-Extended robots token affects AIO/AI Mode. Neither page I fetched mentions it. Google has said elsewhere that it does not, but I did not re-verify that in this session.
- I did not see the date of the current AI features page revision.

## 2. Large studies: overlap with organic top 10, AIO prevalence, query types, click impact

### Takeaway
How many AIO citations also rank in the organic top 10 for the same query depends heavily on method, and the trend is downward. Ahrefs found 76% in July 2025 and about 38% in March 2026. seoClarity found about 32% (Oct 2025) and BrightEdge about 17%. AI Mode overlaps even less (about 12-14% of URLs). AIOs appeared on roughly 13-48% of tracked queries, depending on the keyword set. Prevalence is much higher for long, question-style queries. When an AIO appears, organic CTR falls substantially: about 34-61% across studies.

### Cited Findings
**Overlap with the organic top 10 (AI Overviews)**
- **Ahrefs (Jul 21, 2025).** Sample: 1.9M citations from 1M AIOs, top 3 citations per AIO.
  - 76.10% of cited pages ranked in the top 10, 9.5% ranked 11-100, and 14.4% were outside the top 100.
  - The median organic rank of the top citation was 2.
  - Ahrefs tested the fan-out explanation and did not find support for it at the time.
  — [Ahrefs, 76% of AIO citations from top 10](https://ahrefs.com/blog/search-rankings-ai-citations)
- **Ahrefs update (Mar 2, 2026).** Sample: 863K keyword SERPs and about 4M AIO URLs (Brand Radar).
  - 37.9% of AIO-cited URLs were in the top 10, 31.2% ranked 11-100, and 31.0% were outside the top 100. With organic blue links only, the figures were 37.1%, 26.2% and 36.7%.
  - Ahrefs gives three reasons: the switch to Gemini 3, better parsing on its side, and heavier reliance on fan-out sub-query SERPs.
  - YouTube was 5.6% of all AIO-cited URLs and 18.2% of cited URLs that were outside the top 100.
  — [Ahrefs, 38% of AIO citations from top 10](https://ahrefs.com/blog/ai-overview-citations-top-10)
- **BrightEdge (published Feb 12, 2026; data Feb 2025 to Feb 2026).** No sample size given; the tracked keyword set covers 9 industries.
  - Top-10 overlap was about 17% and flat. Top-100 overlap rose from about 48.7% to 53.1%.
  - By industry: Healthcare about 24%, B2B Tech 22.6%, Education 23.1%, eCommerce 13.4%, Finance 11.3%, Restaurants 9.3%.
  — [BrightEdge, AIOs at one year](https://www.brightedge.com/resources/weekly-ai-search-insights/ai-overviews-one-year-presence-size-citing)
- **seoClarity (Oct 2025).** Sample: 362K US desktop queries. About 32% top-10 overlap. This figure comes from secondary reporting; I did not fetch the primary source. — [aggregated in DEV Community summary](https://dev.to/juanauriti/ai-overviews-overlap-with-top-10-organic-results-dropped-from-76-to-17-in-18-months-50cl)

**AI Mode**
- **SE Ranking (data from 20 Jun 2025).** Sample: 9,721 keywords. 14% exact-URL overlap with the organic top 10, 21.9% domain overlap. — [secondary: SEJ/aggregators](https://www.searchenginejournal.com/study-google-ai-mode-returns-largely-different-results-across-sessions/550249/)
- **Moz (Feb 2026).** Sample: about 40K US and UK queries. 12% of AI Mode top-10 cited URLs matched the organic top 10. seoClarity, using 1,000 queries and 12,011 AI Mode citations, found 19% came from the top 20.
- **Semrush (Jul 2025).** Overlap figures for AI Mode conflict across secondary summaries (32-58% URL level, 51-88% domain level), so treat them as unreliable.
- The Moz, seoClarity and Semrush AI Mode figures all come from secondary search summaries; I could not verify them against primary sources. — [airanklab summary](https://www.airanklab.com/blog/google-ai-mode-vs-ai-overviews)
- **Ahrefs AIO vs AI Mode (2025).** Sample: 730K response pairs.
  - The two answers have 86% semantic similarity, but only 13.7% citation overlap (16% for top-3 citations).
  - YouTube was the most-cited source in AIO. AI Mode leaned more on Wikipedia and Quora.
  - Separately, 45% of AIO citations change between generations.
  — [Ahrefs, AI Overviews vs AI Mode](https://ahrefs.com/blog/ai-overviews-vs-ai-mode)
- An SEJ-reported study found AI Mode returned about 91% different URLs across repeat searches. — [Search Engine Journal](https://www.searchenginejournal.com/study-google-ai-mode-returns-largely-different-results-across-sessions/550249/)

**How often AIOs appear, and on which query types**
- **Pew Research Center.** Browsing data from 900 US adults in March 2025, covering 68,879 unique Google searches; published May and July 2025.
  - 18% of searches produced an AI summary.
  - Rate by query type: 1-2 word queries 8%, queries of 10+ words 53%, question-word queries (who/what/when/why) 60%, full sentences 36%.
  - The median summary was 67 words. 88% cited 3 or more sources.
  — [Pew Research, Jul 22 2025](https://www.pewresearch.org/short-reads/2025/07/22/google-users-are-less-likely-to-click-on-links-when-an-ai-summary-appears-in-the-results/)
- **BrightEdge (tracked set).** AIO presence grew from about 31% (Feb 2025) to about 48% (Feb 2026). AIO height grew from about 1,050 px to about 1,200 px, against a roughly 900 px desktop viewport. — [BrightEdge](https://www.brightedge.com/resources/weekly-ai-search-insights/ai-overviews-one-year-presence-size-citing)
- **Semrush (10M+ keywords, Jan-Nov 2025, published Dec 15, 2025).** I saw these only in secondary coverage.
  - AIOs were on 6.49% of US desktop searches in January 2025 and 13.14% in March 2025. Later reports say nearly 16%.
  - About 88% of AIOs were on informational keywords early on. Over the year, commercial rose from 8.15% to 18.57%, transactional from 1.98% to 13.94%, and navigational from under 1% to over 10%.
  - About 25% of AIO SERPs carried ads by late 2025.
  — [Semrush AIO study](https://www.semrush.com/blog/semrush-ai-overviews-study/); [Search Engine Land](https://searchengineland.com/how-ai-overviews-are-reshaping-google-search-459750)

**Click impact**
- **Pew (Mar 2025 data).**
  - Users clicked a traditional result on 8% of visits that had an AI summary, versus 15% without one.
  - They clicked a link inside the summary on only 1% of visits.
  - Sessions ended on 26% of pages with a summary, versus 16% without.
  — [Pew](https://www.pewresearch.org/short-reads/2025/07/22/google-users-are-less-likely-to-click-on-links-when-an-ai-summary-appears-in-the-results/)
- Google disputed Pew's framing and said it has not seen significant drops in aggregate web traffic. — [secondary via Pew search coverage](https://tech.yahoo.com/ai/articles/people-click-links-less-frequently-224600776.html)
- **Ahrefs.** The first study (Mar 2024 vs Mar 2025) found a -34.5% CTR change at position 1. The update (Dec 2023 vs Dec 2025, 300K keywords, page dated Feb 4, 2026) found -58% at position 1, about -51% at position 2 and about -19% at position 10. — [Ahrefs, AIOs reduce clicks by 58%](https://ahrefs.com/blog/ai-overviews-reduce-clicks-update)
- **Seer Interactive (Sept 2025 update).** Sample: 3,119 informational queries from 42 organizations, with 25.1M organic and 1.1M paid impressions, Jun 2024 to Sep 2025.
  - On queries with an AIO, organic CTR fell 61% and paid CTR fell 68%.
  - Organic CTR on queries without an AIO also fell 41% year over year, to 1.62%.
  - Brands cited in the AIO got 35% more organic clicks and 91% more paid clicks than uncited brands. Seer says it cannot prove the citation caused this.
  — [Seer Interactive](https://www.seerinteractive.com/blog/aio-impact-on-google-ctr-september-2025-update); [Search Engine Land](https://searchengineland.com/google-ai-overviews-drive-61-drop-organic-paid-ctr-464212)

### Inferences
- Ranking in the top 10 for the head term matters less over time. Sub-query and long-tail rankings, plus YouTube presence, increasingly explain citations. This is consistent with fan-out, but Ahrefs' own 2025 test did not confirm fan-out as the cause.
- A tool should present AIO citation as volatile and probabilistic. About 45% of citations change between generations, and AI Mode URLs change about 91% across sessions.
- Every CTR-loss study is correlational or before/after. The losses also mix in other SERP changes, which Seer's no-AIO decline shows.

### Gaps
- I could not fetch the primary seoClarity, SE Ranking, Moz or Semrush AI Mode reports. Their numbers come from secondary summaries and partly conflict.
- I found no Authoritas primary data in this pass.
- I found no reliable AI Mode trigger-rate or CTR data comparable to the AIO data.

## 3. Content characteristics associated with citation

### Takeaway
The evidence is weak and mixed. Google says not to chunk or write "for AI". Correlation studies suggest:
- Page length barely matters.
- Freshness may help, but the evidence conflicts.
- Schema showed no positive effect in one before/after test.
- Wikipedia, YouTube, Reddit, Quora and .gov pages are heavily represented among cited sources.
Practical checks such as answer-first passages and question headings are heuristics. They match how passage retrieval works and how short AIO answers are (median 67 words), but no rigorous study proves they cause citation.

### Cited Findings
- **Sources AIOs cite (Pew).** Wikipedia, YouTube and Reddit together made up 15% of AI-summary sources, versus 17% of standard results. .gov sites made up 6% of AI-summary sources versus 2% of standard results. News sites were 5% in both. — [Pew](https://www.pewresearch.org/short-reads/2025/07/22/google-users-are-less-likely-to-click-on-links-when-an-ai-summary-appears-in-the-results/)
- **YouTube.** Ahrefs reports YouTube as the most-cited domain in AIOs, up 34% over six months, and 5.6% of all AIO-cited URLs. AI Mode favors Wikipedia and Quora more. — [Ahrefs update](https://ahrefs.com/blog/ai-overview-citations-top-10); [Ahrefs AIO vs AI Mode](https://ahrefs.com/blog/ai-overviews-vs-ai-mode)
- **Word count.** An Ahrefs study of 174,048 pages (Dec 2025) reportedly found a 0.04 correlation between word count and AIO citation. The average cited page had 1,282 words, and 53.4% were under 1,000 words. I saw this only in secondary reporting; I did not fetch the Ahrefs page. — [pushleads summary](https://pushleads.com/how-long-should-your-content-be-to-get-cited-by-ai-search-in-2026/). This matches Google's statement that there is "no ideal page length". — [Google](https://developers.google.com/search/docs/appearance/ai-features)
- **Freshness (conflicting).** SE Ranking (2025) reportedly found pages updated in the last 3 months averaged 6 citations, versus 3.6 for older pages. Another analysis of Ahrefs data found no 3-month cliff and an average cited page age of 2.9 years. Both figures are secondary. — [secondary summaries via search](https://loudpixel.ai/blog/optimize-content-ai-overviews-2026). Ahrefs' July 2025 study suggested freshness as a possible factor for citations from outside the top 10. — [Ahrefs](https://ahrefs.com/blog/search-rankings-ai-citations)
- **Schema.** An Ahrefs-attributed test reportedly followed 1,885 pages that added schema against 4,000 control pages. AIO citations changed by -4.6%, and AI Mode (+2.4%) and ChatGPT (+2.2%) changed by amounts indistinguishable from zero. I found this only in a LinkedIn post and blog summaries, not the primary source. — [secondary](https://www.digitalapplied.com/blog/content-strategy-ai-overviews-post-io-guide-2026). This is consistent with Google saying structured data is not required. — [Google](https://developers.google.com/search/docs/appearance/ai-features)
- **Lists and tables.** One vendor blog claims 40-60% of AIOs use lists. I could not verify it. — [nav43](https://nav43.com/blog/ai-seo-content-format-structures-that-rank-in-answer-engines/). DataForSEO's AIO schema includes dedicated `ai_overview_table_element` and `ai_overview_video_element` types, so AIOs do render tables and videos. — [DataForSEO docs](https://docs.dataforseo.com/v3/serp/google/organic/live/advanced/)
- **Passages.** DataForSEO returns, for each AIO reference, a `text` field: the "text snippet from the page that was used to generate the ai_overview_element". This means you can see the exact passage that was extracted. — [DataForSEO docs](https://docs.dataforseo.com/v3/serp/google/organic/live/advanced/). iPullRank describes a Google patent covering "selecting and extracting passage-based information" for fan-out summaries. — [iPullRank](https://ipullrank.com/expanding-queries-with-fanout)
- **Google's own content guidance.** First-hand or expert, non-commodity content; accurate and current facts; clear headings; supporting images and video. — [Google](https://developers.google.com/search/docs/appearance/ai-features)

### Inferences (heuristic checks a tool could automate; label all as correlational/unproven)
1. **Snippet eligibility (hard gate).** The page is indexable, and has no `nosnippet`, no `max-snippet:0` and no very low `max-snippet`. The key answer is not inside `data-nosnippet`. Main content renders without being blocked by JavaScript.
2. **Answer-first passage.** Under each H2/H3, the first one or two sentences (roughly 40-80 words, matching the 67-word median AIO length) directly answer the heading's question. This is a heuristic, not a proven factor.
3. **Question or sub-intent headings.** Headings map to the fan-out sub-questions (see section 4).
4. **Self-contained sections.** Each section makes sense when lifted out on its own: no "as mentioned above", and the entity name is repeated. This helps passage extraction without "chunking for AI", which Google says to ignore.
5. **Structured comparisons.** Use real HTML tables or lists for comparisons and steps.
6. **Freshness.** A visible last-updated date and current figures. The evidence conflicts, so report it as a soft signal.
7. **Original value.** Flag "commodity" content: low novelty against the current top results, and no first-hand data, examples or author expertise. Google's explicit criterion.
8. **Multimedia.** A relevant image or video exists. YouTube is the most-cited AIO domain, so consider recommending a companion video.
9. **Don't recommend** llms.txt, AI-specific schema, keyword-variant page farms, or minimum word counts. Google says these do not help, and scaled pages risk spam action.

### Gaps
- I found no rigorous causal study (a controlled experiment) showing that answer-first formatting, question headings or lists increase AIO citation.
- I could not obtain primary-source verification for the Ahrefs word-count and schema studies or for SE Ranking's freshness data.
- I did not establish Reddit's share of citations specifically, or a separate share for forums, beyond Pew's combined 15% for Wikipedia, YouTube and Reddit.
- Entity clarity and brand mentions: I found no solid study tying them to AIO citation. Google says to ignore chasing inauthentic mentions.

## 4. Query fan-out and keyword/topic research

### Takeaway
AI Mode, and per Google's docs AIOs as well, expand a query into sub-queries and retrieve results for each. So the unit of optimization moves from one keyword to the set of sub-questions around it. The sub-queries are unstable and cannot be observed directly, which is why tools simulate them.

### Cited Findings
- Google officially says the model "generates several related queries" (fan-out) to retrieve more results, giving the lawn-weed example. — [Google Search Central](https://developers.google.com/search/docs/appearance/ai-features)
- AI Mode breaks a question "into subtopics and issuing a multitude of queries simultaneously". Deep Search issues "hundreds of searches". — [Google blog I/O 2025](https://blog.google/products/search/google-search-ai-mode-update/)
- iPullRank:
  - It ties fan-out to a patent on generating fan-out queries and extracting passages.
  - Simple factual queries get minimal decomposition.
  - Its Qforia tool generates synthetic fan-out queries.
  — [iPullRank: Expanding queries with fan-out](https://ipullrank.com/expanding-queries-with-fanout); [iPullRank: Query fan-out how-to](https://ipullrank.com/query-fanout-how-to)
- Secondary reports put fan-out at about 6-20 sub-queries per query. One study found only about 27% of sub-queries stable across repeated runs, with 66% appearing only once. Both figures are unverified. — [Surfer: query fan-out](https://surferseo.com/blog/query-fan-out); [Search Engine Land guide](https://searchengineland.com/guide/how-to-optimize-for-query-fan-out)
- Ahrefs (Mar 2026) attributes part of the fall from 76% to 38% top-10 overlap to citations drawn from fan-out sub-query SERPs. In July 2025 Ahrefs' test had not supported fan-out as the explanation. — [Ahrefs 2026](https://ahrefs.com/blog/ai-overview-citations-top-10); [Ahrefs 2025](https://ahrefs.com/blog/search-rankings-ai-citations)

### Inferences
- Topic research feature: for a seed keyword, generate a sub-question set from several sources: People Also Ask, related searches, LLM-simulated fan-out (similar to Qforia), and AIO reference texts from the SERP API. Then score draft coverage of each sub-question, so each important sub-question has an answering passage.
- Generated fan-out queries must be labelled as estimates. Google does not publish the actual sub-queries, and they vary between runs.
- Covering sub-questions in one comprehensive page fits Google's advice. Creating many thin pages, one per variant, conflicts with its scaled-content guidance.

### Gaps
- I found no official Google figure for the number of fan-out queries in AIO versus AI Mode.
- I found no public data source that exposes the real fan-out queries.

## 5. Detecting AIO presence and cited domains with tools (DataForSEO), and what cannot be guaranteed

### Takeaway
SERP APIs such as DataForSEO return an `ai_overview` element with references (domain, URL, title, and the source text used). A tool can record whether an AIO appeared and who was cited for a given keyword, location, device and moment. It cannot guarantee that the AIO will appear, which sources will be cited, or that a page will be cited after changes.

### Cited Findings
- **Item types.** DataForSEO Google Organic SERP Advanced lists `ai_overview` among `item_types`. — [DataForSEO SERP Advanced docs](https://docs.dataforseo.com/v3/serp/google/organic/live/advanced/)
- **Async loading.**
  - The `load_async_ai_overview` parameter (boolean, default false) requests AIOs that load asynchronously. With false, you only get AIO items from cache.
  - It costs an extra $0.002 per request. The charge is refunded if the element is absent or `asynchronous_ai_overview` is false.
  — [DataForSEO docs](https://docs.dataforseo.com/v3/serp/google/organic/live/advanced/)
- **Element structure.** I confirmed this from the `knowledge_graph_ai_overview_item` definition. The main `ai_overview` item uses the same sub-elements, but I did not read its definition directly.
  - Top-level fields: `asynchronous_ai_overview` and `items`.
  - Item types: `ai_overview_element` (title, text, markdown, links, images, references), `ai_overview_video_element`, `ai_overview_table_element` and `ai_overview_expanded_element`.
  - Each reference has `type: ai_overview_reference`, `source`, `domain`, `url`, `title` and `text` ("text snippet from the page that was used to generate the ai_overview_element").
  — [DataForSEO docs](https://docs.dataforseo.com/v3/serp/google/organic/live/advanced/)
- **AI Mode endpoints.** DataForSEO has separate Google AI Mode SERP endpoints (Task POST, Tasks Ready, Task GET, Live). — [DataForSEO docs navigation](https://docs.dataforseo.com/v3/serp/google/organic/live/advanced/)
- **What cannot be guaranteed:**
  - Google: meeting requirements "doesn't guarantee" crawling, indexing or serving. — [Google](https://developers.google.com/search/docs/appearance/ai-features)
  - 45% of AIO citations change between generations. — [Ahrefs](https://ahrefs.com/blog/ai-overviews-vs-ai-mode)
  - AI Mode URLs change about 91% across repeat searches. — [SEJ](https://www.searchenginejournal.com/study-google-ai-mode-returns-largely-different-results-across-sessions/550249/)
  - Pew notes that AI summaries change over time. — [Pew](https://www.pewresearch.org/short-reads/2025/07/22/google-users-are-less-likely-to-click-on-links-when-an-ai-summary-appears-in-the-results/)

### Inferences
- Feature design:
  - Store a per-keyword snapshot: AIO present (yes/no), cited domains and URLs, the user's domain cited (yes/no), and reference `text` passages, together with date, location, device and language.
  - Show a timestamp and "snapshot" label on every result.
  - Re-check periodically and report citation frequency over N checks instead of a single yes/no.
- For first-party truth, use Search Console's generative AI performance and impression-share reports where available. — [Google](https://developers.google.com/search/docs/appearance/ai-features)
- Never promise "rank in AI Overviews". A tool can only assess eligibility, compare coverage against observed cited passages, and track outcomes.

### Gaps
- I did not read the exact top-level `ai_overview` field list in the main SERP response, nor the AI Mode endpoint's response schema. I inferred them from the knowledge-graph AIO variant and navigation.
- I did not verify DataForSEO's per-request base pricing.
- I have no data on how often cached and live AIO results differ.
