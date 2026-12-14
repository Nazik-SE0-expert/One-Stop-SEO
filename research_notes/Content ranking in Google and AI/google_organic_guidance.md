# Google's Official Guidance and Evidence on What Makes Content Rank in Google Organic Search (2024-2026), Especially AI-Assisted Content

Research date: 2026-12-10. Labels used: **[OFFICIAL]** = Google's own documentation or statement; **[INDUSTRY]** = third-party analysis or study; **[LEAK]** = 2024 Content Warehouse API documentation leak, as read by third parties; **[OLDER]** = from before 2024 and flagged as such. Google's live docs pages that were fetched showed no "last updated" date in the fetched text, so treat them as "current as of Dec 2026".

## 1. Google's "helpful, reliable, people-first content" guidance and the Search Quality Rater Guidelines (QRG)

### Takeaway
Google's stated ranking target is original, accurate, people-first content with clear "Who / How / Why" signals. Trust is the most important part of E-E-A-T, and YMYL topics get extra weight. The January 2025 QRG told raters to give the **Lowest** rating to main content that is mostly AI-generated or paraphrased with little added value. Rater scores do not directly set rankings. Google uses them to evaluate its ranking systems.

### Cited Findings
**Helpful content guidance (developers.google.com, live page, no date shown) [OFFICIAL]**
- Content and quality questions: Does the content offer original information, reporting, research or analysis? Does it cover the topic substantially and comprehensively, with insight beyond the obvious? If it draws on other sources, does it add real value rather than copy or rewrite them? Do the title and headings describe the content accurately, without exaggeration or shock value? Would someone bookmark or share it? Is it free of spelling and style problems, and not mass-produced or outsourced across a large network? — [Google: Creating helpful content](https://developers.google.com/search/docs/fundamentals/creating-helpful-content)
- Expertise questions: Does the page show trust signals such as clear sourcing, evidence of expertise, and author or About-page information? Was it written or reviewed by someone who knows the topic? Does it contain easily verified factual errors? — [Google: Creating helpful content](https://developers.google.com/search/docs/fundamentals/creating-helpful-content)
- People-first questions: Is there an audience that would find the content useful if they came to the site directly? Does it show first-hand experience? Does the site have a clear focus? Do readers leave feeling they learned enough to reach their goal? — [Google: Creating helpful content](https://developers.google.com/search/docs/fundamentals/creating-helpful-content)
- Search-engine-first warning signs:
  - content made mainly to attract search visits
  - lots of content on many topics in the hope some of it ranks
  - "extensive automation" to produce content on many topics
  - summarizing others without adding value
  - chasing trends that don't fit the audience
  - entering niche topics without expertise
  
  — [Google: Creating helpful content](https://developers.google.com/search/docs/fundamentals/creating-helpful-content)
- Word count: "Are you writing to a particular word count because you've heard or read that Google has a preferred word count? (No, we don't.)" — [Google: Creating helpful content](https://developers.google.com/search/docs/fundamentals/creating-helpful-content)
- Freshness manipulation: "Are you changing the date of pages to make them seem fresh when the content has not substantially changed?" Adding or removing content mainly to look fresh is listed as a warning sign, followed by "(No, it won't)". — [Google: Creating helpful content](https://developers.google.com/search/docs/fundamentals/creating-helpful-content)
- E-E-A-T: "Of these aspects, trust is most important." Content doesn't need to show all four. E-E-A-T is not itself a ranking factor, but Google's systems give extra weight to it for YMYL topics (health, financial stability, safety, societal well-being). "Search raters have no control over how pages rank." — [Google: Creating helpful content](https://developers.google.com/search/docs/fundamentals/creating-helpful-content)
- Who: "We strongly encourage adding accurate authorship information," for example bylines that link to author background. Fabricated creator profiles (AI-generated headshots, made-up names, false credentials) are deceptive: "Any form of deception makes a page untrustworthy to both users and our automated quality systems." — [Google: Creating helpful content](https://developers.google.com/search/docs/fundamentals/creating-helpful-content)
- How: Explain how the content was made, for example how products were tested, with evidence such as photos. This applies to automated, AI-generated and AI-assisted content. Disclose AI or automation use and explain why it was useful, "when it would be reasonably expected." — [Google: Creating helpful content](https://developers.google.com/search/docs/fundamentals/creating-helpful-content)
- Why: Google calls this "perhaps the most important question." Using automation, including AI, "to produce content for the primary purpose of manipulating search rankings" violates the spam policies. — [Google: Creating helpful content](https://developers.google.com/search/docs/fundamentals/creating-helpful-content)
- Main content criteria raters assess: effort, originality, talent or skill, and accuracy. For YMYL topics, accuracy must be high and consistent with expert consensus. — [Google: Creating helpful content](https://developers.google.com/search/docs/fundamentals/creating-helpful-content)

**Search Quality Rater Guidelines [OFFICIAL document, read through industry coverage]**
- January 23, 2025 edition (grew from about 170 to 181 pages):
  - first definition of generative AI (Section 2.1)
  - added definitions of expired domain abuse, site reputation abuse and scaled content abuse to the Lowest-quality sections (4.0-4.6, substantially revised)
  - raters must turn off ad blockers
  
  — [Search Engine Journal, Jan 26 2025](https://www.searchenginejournal.com/google-updates-search-quality-rater-guidelines-what-to-know/538259/); [Search Engine Land](https://searchengineland.com/google-quality-raters-content-ai-generated-454161)
- Section 4.7 gives a Lowest example: an article containing "As a language model, I don't have real-time data". In other words, unedited LLM boilerplate is a Lowest signal. — [Search Engine Journal, Jan 26 2025](https://www.searchenginejournal.com/google-updates-search-quality-rater-guidelines-what-to-know/538259/)
- Raters should give Lowest when all or almost all of the main content is copied, paraphrased, AI-generated or otherwise auto-generated with little or no effort, originality or added value. Low applies when some main content is reused but there is at least minimal curation effort. The guidelines give no textual markers for detecting AI. — [Search Engine Land](https://searchengineland.com/google-quality-raters-content-ai-generated-lowest-quality-454161); [Originality.ai summary](https://originality.ai/blog/google-search-quality-rater-guidelines-ai) (I could not fetch the Search Engine Land article directly (HTTP 403), so this is from search snippets.)
- September 11, 2025 QRG update: added AI Overview examples and clarified YMYL definitions. — [Search Engine Roundtable](https://www.seroundtable.com/google-ads-related-searches-based-on-your-browsing-40092.html) (headline only; I did not read the details)
- PPC Land reports two 2026 items: on May 15, 2026 Google said its spam policies, including scaled content abuse, apply to content surfaced in AI Overviews and AI Mode; and on October 1, 2026 Google revised its generative-AI content guide. **Only one source; unverified.** — [PPC Land](https://ppc.land/google-updates-quality-rater-guidelines-with-ai-content-evaluation-criteria/)

### Inferences
- A tool can turn the self-assessment questions into a rubric. Some checks can be automated with heuristics: sourcing present, byline present, title and H1 consistent, no LLM boilerplate. Others need human or LLM judgment: originality, first-hand experience, accuracy.
- Detecting leftover LLM boilerplate ("As an AI language model", "I don't have real-time data", "As of my last update") is a direct, high-value check, because the QRG names it as a Lowest example.

### Gaps
- I did not fetch and read the QRG PDF itself (guidelines.raterhub.com). The section numbers and quotes above come from trade-press coverage.
- I could not confirm whether a QRG version after September 2025 exists.

## 2. Spam policies (scaled content, site reputation, expired domains) and Google's position on AI content

### Takeaway
Since March 2024, scaled content abuse has been defined by **purpose and value**, not by method: "automation, human efforts, or some combination" all count. Google's position since February 2023 is that AI use is fine as long as the content is helpful and not made mainly to manipulate rankings. Google requires manual fact-checking of AI output, including its metadata.

### Cited Findings
- March 5, 2024 announcement [OFFICIAL]:
  - new spam policies: expired domain abuse, scaled content abuse, site reputation abuse
  - scaled content abuse applies "whether content is produced through automation, human efforts, or some combination of human and automated processes"
  - the site reputation policy took effect May 5, 2024
  - the March 2024 core update was "more complex" than usual
  
  — [Google Search Central Blog, Mar 5 2024](https://developers.google.com/search/blog/2024/03/core-update-spam-policies)
- Spam policy definitions (live page) [OFFICIAL]:
  - Scaled content abuse: "when many pages are generated for the primary purpose of manipulating search rankings". Example: "Using generative AI tools or other similar tools to generate many pages without adding value for users".
  - Expired domain abuse: "an expired domain name is purchased and repurposed primarily to manipulate search rankings". Example: casino content on a former elementary-school site.
  - Site reputation abuse: third-party content published on a host site mainly to exploit its ranking signals. "Having third-party content alone isn't inconsistent with the site reputation policy". UGC forums and comment sections are not violations.
  - Thin affiliation: product descriptions and reviews copied from the merchant.
  - Scraping: republishing without added value or citation.
  - Keyword stuffing.
  - Doorway abuse: "substantially similar pages that are closer to search results than a clearly defined, browseable hierarchy".
  
  — [Google spam policies](https://developers.google.com/search/docs/essentials/spam-policies)
- Site reputation policy update, August 28, 2026 [OFFICIAL]: Google "clarifying the criteria". From August 30, 2026, site reputation manual actions no longer affect results for users in the EEA, following a European Commission mandate. Instead, the offending section "may be separated" in Google's systems so it "rank[s] independently from the rest of the site". Outside the EEA, manual actions still apply to the affected portion of the site. — [Google Search Central Blog, Aug 28 2026](https://developers.google.com/search/blog/2026/08/update-site-reputation-policy); [Search Engine Land](https://searchengineland.com/google-wont-respect-manual-actions-for-site-reputation-abuse-in-european-economic-area-486047). Trade press reports four review factors in the revised docs ([Search Engine Journal](https://www.searchenginejournal.com/google-updates-site-reputation-abuse-policy-removes-penalties-in-eea/587423/)), but the Google blog text I fetched did not list them.
- AI content position, February 8, 2023 [OFFICIAL, OLDER but still current]:
  - "focus on the quality of content, rather than how content is produced"
  - using AI is not against the guidelines; using it primarily to manipulate rankings is
  - AI gives content no ranking advantage
  - disclose when readers would expect it
  - listing AI as the author is "probably not the best" approach
  
  — [Google Search Central Blog, Feb 8 2023](https://developers.google.com/search/blog/2023/02/google-search-and-ai-content)
- Generative-AI content guidance (live page) [OFFICIAL]:
  - "It is critical to manually factcheck and review all AI-generated content for accuracy and trustworthiness before publishing."
  - The review applies to title elements, meta descriptions, structured data and image alt text.
  - Structured data must be validated.
  - Ecommerce: AI-generated images must carry IPTC DigitalSourceType metadata, and AI-generated product titles and descriptions must be labeled as AI-generated.
  
  — [Google: Using gen AI content](https://developers.google.com/search/docs/fundamentals/using-gen-ai-content)

### Inferences
- For a content tool, the policy risk depends on volume combined with low added value, not on whether AI was used. Useful safeguards: limits on bulk or templated page generation, near-duplicate detection across a site's pages (doorway and scaled patterns), a required human-review step, and a fact-check checklist that covers metadata and alt text.

### Gaps
- Google has published no numeric thresholds (pages per day, similarity %) for "scaled" content, so they cannot be checked exactly.
- I did not verify the four factors in the 2026 site-reputation docs against the primary source.

## 3. Core updates 2024-2026 and the 2024 API leak

### Takeaway
The helpful content system was folded into core ranking in March 2024. Core updates have continued two to four times a year through November 2026. The 2024 leak is authentic but has no weights or usage confirmation. Treat leak attributes as **hypotheses**, not confirmed ranking factors.

### Cited Findings
- Ranking systems guide [OFFICIAL]:
  - The helpful content system is listed under "Retired systems". In March 2024 it "became part of our core ranking systems."
  - Ranking systems work "on the page level", with site-wide signals also contributing. "Having some good site-wide signals does not mean that all content from a site will always rank highly."
  - Other active systems: freshness ("query deserves freshness"), original content (canonical guidance), reviews, site diversity (usually no more than two listings per site in top results), and link analysis/PageRank.
  
  — [Google ranking systems guide](https://developers.google.com/search/docs/appearance/ranking-systems-guide)
- Confirmed core updates [INDUSTRY reporting of Google's Search Status Dashboard]:

  | Update | Dates | Source |
  |---|---|---|
  | March 2025 | Mar 13-27 | Search Engine Roundtable list |
  | June 2025 | Jun 30-Jul 17 | Search Engine Roundtable list |
  | December 2025 | Dec 11-29 | Search Engine Roundtable list |
  | March 2026 | Mar 27-Apr 8 | Search Engine Land |
  | May 2026 | from May 21; called a "regular update" | Search Engine Roundtable |
  | November 2026 | from Nov 10; up to two weeks | Search Engine Journal |

  Google's documentation now also says smaller core updates happen continuously. Sources: [Search Engine Roundtable list](https://www.seroundtable.com/google-november-2026-core-update-42504.html), [Search Engine Land](https://searchengineland.com/google-march-2026-core-update-rollout-is-now-complete-473883), [Search Engine Roundtable](https://www.seroundtable.com/google-may-2026-core-update-41367.html), [Search Engine Journal](https://www.searchenginejournal.com/google-november-2026-core-update/596614/), [SEJ on continuous updates](https://www.searchenginejournal.com/google-confirms-march-2026-core-update-is-complete/). The Search Engine Roundtable list has internal inconsistencies, so treat its dates as approximate.
- Leak overview [LEAK, Mike King/iPullRank, May 27 2024]:
  - Scale: about 2,596 modules and 14,014 attributes. Architecture is about March 2024.
  - No weights and no source code were included. Some attributes are deprecated.
  - Attributes named:
    - `siteAuthority`
    - NavBoost click metrics (`goodClicks`, `badClicks`, `lastLongestClicks`)
    - `chromeInTotal` (Chrome views)
    - date attributes (`bylineDate`, `syntacticDate` from the URL or title, `semanticDate` from content)
    - author fields (`isAuthor`)
    - `titlematchScore`
    - `OriginalContentScore` (short pages)
    - a keyword-stuffing score
    - `siteFocusScore` and `siteRadius` (topical focus from embeddings)
    - `hostAge` (used to "sandbox fresh spam")
    - demotions: anchor mismatch, exact-match domains, product reviews, Panda-like
  - Documents are truncated at a maximum token count.
  
  — [iPullRank](https://ipullrank.com/google-algo-leak)
- Google's response [OFFICIAL, via press]: Google confirmed the documents were real but warned against "inaccurate assumptions about Search based on out-of-context, outdated, or incomplete information." It added that items "may have never been used", may have been tested, or may have changed. — [Search Engine Land](https://searchengineland.com/google-responds-to-leak-documentation-lacks-context-442705); [MediaPost](https://www.mediapost.com/publications/article/396445)
- NavBoost and click use were also discussed in sworn testimony in the U.S. v. Google antitrust trial. I did not fetch a source for this, so it is noted here for context only.

### Inferences
- Leak signals that map to tool checks, all **unconfirmed weighting**:
  - a title that matches target queries (`titlematchScore`)
  - key content placed early (token truncation)
  - consistent dates in byline, URL/title and content (three date attributes)
  - topical focus of the site (`siteFocusScore` / `siteRadius`)
  - original content on short pages
  - no keyword stuffing
- Click and Chrome signals (NavBoost) mean user satisfaction matters, but a content tool cannot measure or guarantee them before publishing.

### Gaps
- None of the leak attributes have known weights, and their current use is not confirmed. I found no official Google confirmation for any specific attribute.
- I did not fetch Google's statement on what the 2024-2026 core updates targeted, beyond "more helpful results".

## 4. Evidence on on-page factors

### Takeaway
Google's own guidance stresses accurate titles and headings, originality, first-hand experience, honest dates, bylines and validated structured data. It denies any preferred word count. Core Web Vitals are used, but relevance outranks page experience. FAQ rich results disappeared in May 2026, and HowTo was deprecated in 2023.

### Cited Findings
- **Titles and headings [OFFICIAL]:** Titles and headings should describe the content accurately, without exaggeration or shock value. — [Google: Creating helpful content](https://developers.google.com/search/docs/fundamentals/creating-helpful-content). The leak names `titlematchScore` [LEAK]. — [iPullRank](https://ipullrank.com/google-algo-leak)
- **Word count and depth [OFFICIAL]:** Google has no preferred word count, but it does reward substantial, comprehensive coverage with "insight beyond the obvious". — [Google: Creating helpful content](https://developers.google.com/search/docs/fundamentals/creating-helpful-content)
- **Information gain and originality [OFFICIAL]:** Original content systems keep original sources ahead of pages that only cite them. The reviews system rewards "insightful analysis and original research". The self-assessment asks for original information, reporting, research or analysis. — [Google ranking systems guide](https://developers.google.com/search/docs/appearance/ranking-systems-guide); [Google: Creating helpful content](https://developers.google.com/search/docs/fundamentals/creating-helpful-content)
- **First-hand experience [OFFICIAL]:** Google lists the "Experience" in E-E-A-T and asks for evidence such as photos of tested products. — [Google: Creating helpful content](https://developers.google.com/search/docs/fundamentals/creating-helpful-content)
- **Freshness and dates [OFFICIAL + LEAK]:**
  - Freshness boosts apply only where fresh content is expected ("query deserves freshness"). — [Google ranking systems guide](https://developers.google.com/search/docs/appearance/ranking-systems-guide)
  - Changing dates without substantive changes is a warning sign. — [Google: Creating helpful content](https://developers.google.com/search/docs/fundamentals/creating-helpful-content)
  - The leak shows three date sources (byline, syntactic, semantic). — [iPullRank](https://ipullrank.com/google-algo-leak)
- **Author bylines [OFFICIAL]:** "We strongly encourage adding accurate authorship information." Fake authors are deceptive. — [Google: Creating helpful content](https://developers.google.com/search/docs/fundamentals/creating-helpful-content)
- **Links [OFFICIAL]:** Google uses link analysis, including PageRank, to understand what pages are about and which are helpful. — [Google ranking systems guide](https://developers.google.com/search/docs/appearance/ranking-systems-guide). I did not fetch Google's specific internal-linking guidance (descriptive anchor text, crawlable links). See Gaps.
- **Structured data [OFFICIAL + INDUSTRY]:**
  - HowTo rich results were deprecated in 2023, first on mobile and then on desktop. — [Google blog, Aug 8 2023](https://developers.google.com/search/blog/2023/08/howto-faq-changes); [Search Engine Land](https://searchengineland.com/google-search-stops-showing-how-to-rich-results-desktop-431947) [OLDER]
  - FAQ rich results were limited to authoritative government and health sites in August 2023. They stopped appearing entirely on May 7, 2026. Google's doc: "FAQ rich results are no longer appearing in Google Search." The search appearance filter, rich result report and Rich Results Test support were dropped in June 2026, and API support was removed in August 2026. The markup is harmless if left on the page. — [Search Engine Journal, May 10 2026](https://www.searchenginejournal.com/google-drops-faq-rich-results-from-search/574429/)
  - AI-generated structured data must be reviewed and validated. — [Google: Using gen AI content](https://developers.google.com/search/docs/fundamentals/using-gen-ai-content)
- **Core Web Vitals and page experience [OFFICIAL]:**
  - "Core Web Vitals are used by our ranking systems."
  - "There is no single signal."
  - Good scores don't guarantee top rankings. Chasing a perfect score "just for SEO reasons may not be the best use of your time."
  - Other page experience aspects "don't directly help your website rank higher".
  - Google shows "the most relevant content, even if the page experience is sub-par."
  
  — [Google: Page experience](https://developers.google.com/search/docs/appearance/page-experience)
- **AI content and rankings evidence [INDUSTRY]:**
  - 2025 Ahrefs study: about 600,000 pages (top 20 results for 100,000 keywords). Correlation between AI share and rank was 0.011, effectively zero. 86.5% of top pages contained some AI, and 4.6% were fully AI. — [Search Engine Journal](https://www.searchenginejournal.com/ai-content-google-rankings-study/550656/); [Ahrefs](https://ahrefs.com/blog/ai-generated-content-does-not-hurt-your-google-rankings/)
  - July 27, 2026 Ahrefs follow-up (1,000,000 top-10 pages, June 2026, with GSC data):
    - In the top 3, 5.3% of pages were 100% AI-generated and 82.2% were under 50% AI.
    - Average AI share rose slightly from 27.1% at position 1 to 30.9% at position 10.
    - Indexation fell from 49.28% for low-AI pages to 40.35% for very-high-AI pages.
    - Low- and moderate-AI pages got 2-3x the impressions of high-AI pages.
    
    Ahrefs' conclusion: Google targets low-quality content, which often overlaps with heavy AI use. The data shows correlation, not causation, and the detector only runs on pages of 350+ words. — [Ahrefs, Jul 27 2026](https://ahrefs.com/blog/google-doesnt-punish-ai-content/)
  - The two Ahrefs studies differ (no correlation in 2025, a weak negative association in 2026). Both rely on Ahrefs' own detector.

### Inferences
- The 2026 Ahrefs data suggests heavily AI-written pages are less likely to be indexed and get fewer impressions. A tool should push for human editing and original additions rather than one-shot generation.
- A word-count target is not a valid quality score. Compare coverage against the SERP's subtopics instead.

### Gaps
- I found no official Google confirmation of "information gain" as a named ranking signal. The idea comes from a Google patent and from industry commentary, neither of which I fetched.
- I found no 2024-2026 primary source on H1 or heading-hierarchy effects beyond the "accurate headings" guidance.
- I did not fetch Google's title-link or link best-practice docs, or any independent correlation studies on CWV, bylines or internal links.

## 5. Which factors a tool can check automatically, and which it cannot guarantee

### Takeaway
A tool can reliably check structure, metadata, technical hygiene, boilerplate, duplication and disclosure. Originality, accuracy, experience and E-E-A-T can only be estimated with heuristics or an LLM, and they need human verification. Rankings, click satisfaction (NavBoost), site authority and core-update outcomes cannot be guaranteed. Everything below is my inference from the sources in sections 1-4.

### Cited Findings
- **Automatable (deterministic):**
  - title present, accurate and query-relevant; one H1; logical H2/H3 structure [Google: headings accurate](https://developers.google.com/search/docs/fundamentals/creating-helpful-content)
  - meta description and alt text present and reviewed [Google gen AI](https://developers.google.com/search/docs/fundamentals/using-gen-ai-content)
  - byline and author-bio link present; author page exists [Google: Creating helpful content](https://developers.google.com/search/docs/fundamentals/creating-helpful-content)
  - visible date consistent with the schema `datePublished`/`dateModified` and the URL; flag "date changed with no content change" [Google: Creating helpful content](https://developers.google.com/search/docs/fundamentals/creating-helpful-content); [iPullRank](https://ipullrank.com/google-algo-leak)
  - structured data validates; warn that FAQ and HowTo markup no longer produce rich results [SEJ](https://www.searchenginejournal.com/google-drops-faq-rich-results-from-search/574429/)
  - leftover LLM boilerplate such as "As a language model" [SEJ QRG](https://www.searchenginejournal.com/google-updates-search-quality-rater-guidelines-what-to-know/538259/)
  - keyword stuffing density [Google spam policies](https://developers.google.com/search/docs/essentials/spam-policies)
  - near-duplicate or templated pages across the site (doorway and scaled risk) [Google spam policies](https://developers.google.com/search/docs/essentials/spam-policies)
  - AI-disclosure note; IPTC DigitalSourceType on AI images for ecommerce [Google gen AI](https://developers.google.com/search/docs/fundamentals/using-gen-ai-content)
  - CWV via the PageSpeed Insights/CrUX API [Google: Page experience](https://developers.google.com/search/docs/appearance/page-experience)
- **Estimable only (heuristic or LLM judgment, needs human confirmation):**
  - originality / information gain against the top-ranking pages
  - presence of first-hand-experience markers (photos, "we tested", original data)
  - citations to sources
  - YMYL topic detection that triggers stricter review
  - factual accuracy (Google requires a *manual* fact-check of AI content)
  
  — [Google gen AI](https://developers.google.com/search/docs/fundamentals/using-gen-ai-content)
- **Not measurable or not guaranteeable:**
  - actual rankings
  - user click satisfaction (NavBoost, from the leak)
  - site-level authority and topical focus as Google computes them
  - core-update effects
  - whether Google classifies content as scaled abuse
  - AI-detector scores (Ahrefs itself says detection "is not perfect")
  
  — [iPullRank](https://ipullrank.com/google-algo-leak); [Ahrefs 2026](https://ahrefs.com/blog/google-doesnt-punish-ai-content/); [Google: Page experience](https://developers.google.com/search/docs/appearance/page-experience)

### Inferences
- UI wording should present scores as "alignment with Google's published guidance", never as "ranking guaranteed". Google itself says good CWV scores and site signals don't guarantee rankings.
- An AI-detector score should not be used as a pass/fail gate, because Google judges value, not the method used to produce content.

### Gaps
- No public dataset validates the combined predictive power of these automated checks for rankings. Any "SEO score" a tool computes is a proxy with unknown correlation to actual rank.
