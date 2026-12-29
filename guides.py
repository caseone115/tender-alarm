"""Static guide pages for Tender Alarm — the search-visible, genuinely useful part."""

GUIDES = [
    ("guides/how-to-find-australian-government-tenders.html",
     "How to find Australian Government tenders (and the ones nobody sees)",
     "Where Commonwealth and state tender opportunities are published, how to search them, and the quieter channels — panels, prequalification schemes and direct approaches."),
    ("guides/what-is-an-approach-to-market.html",
     "What is an approach to market (ATM)?",
     "An ATM is the document that tells you what the buyer wants, how they will score you and when the response closes. What is in it, what open/selective/limited mean, what a panel is."),
    ("guides/reading-government-contract-awards.html",
     "What government contract awards tell you before you bid",
     "How to use published AusTender contract notices to understand a buyer's spend, the incumbents, typical contract sizes and when the current arrangements expire."),
    ("guides/contracts-expiring-soon.html",
     "Government contracts expiring soon: how to find the next re-tender",
     "How to use published contract end dates to find work that is about to come back to market, and how to judge whether a contract is really likely to be re-awarded."),
]

SHELL = """<h1>{title}</h1>
<p class="lead">{desc}</p>
{body}
<p class="meta">Tender Alarm publishes every AusTender contract notice as a page you can find in a search engine.
<a href="../index.html">Browse the latest awards</a>.</p>"""

BODIES = {
"guides/how-to-find-australian-government-tenders.html": """
<h2>Commonwealth opportunities: AusTender</h2>
<p>AusTender is the Australian Government's procurement information system, run by the Department of Finance.
Open approaches to market (tenders currently accepting responses) are published there, along with contract
notices once an award is made. It is free to register and free to search. If you want to bid for Commonwealth
work, create an account, complete your organisation details, and set up saved searches for the categories you
can deliver.</p>
<p>The trap is searching only by keyword. The keyword in a tender title is written by whoever drafted it, and
the same service is described in many different ways: "cleaning services", "facility services", "domestic
services". Search by category as well, and watch the entity as well as the words — a buyer that has bought your
service before is the most likely to buy it again.</p>
<h2>State and territory systems</h2>
<p>State agencies publish through their own portals: QTenders in Queensland, eTendering in New South Wales,
Tenders Victoria, SA Tenders and Contracts, Tenders WA, and the Northern Territory's system. Local councils vary
— many publish on their own websites, some use a state portal, and some use a commercial tender platform.</p>
<p>There is no single list of every opportunity in the country. Practically, that means four or five logins, each
with its own saved searches, checked weekly.</p>
<h2>The channels that get fewer eyes</h2>
<ul class="list">
<li><strong>Standing offer panels and supply arrangements.</strong> Many recurring services are bought through an
established panel rather than a new tender. If you are not on the panel, you cannot quote, however good your
price is. Panels are refreshed periodically and the refresh is published; the panel's own documentation tells you
when.</li>
<li><strong>Prequalification and supplier registers.</strong> Some entities require you to be registered before
they will approach you at all (construction and IT are the common ones). Registration is usually a written
application you can prepare once and reuse.</li>
<li><strong>Direct approaches under a threshold.</strong> Below a threshold set by each entity, procurement can be
done by obtaining a small number of quotes rather than running an open process. Being known to a buyer matters
disproportionately here.</li>
<li><strong>Subcontracting.</strong> The large primes who win multi-million-dollar contracts need local suppliers.
Look up who has been winning the work and approach <em>them</em>, not only the government.</li>
</ul>
<h2>A weekly routine that actually finds things</h2>
<ul class="list">
<li>Monday: check the saved searches on each portal; anything that looks close to a fit, download it and read
the evaluation criteria.</li>
<li>Check the contract award data for your categories — who bought, from whom, for how much, and what the
contract period is. An arrangement ending in six months is an opportunity with a lead time.</li>
<li>Keep a one-page record of every tender you decided not to bid, with the reason. Within a quarter you will
see the pattern in what you consistently win and what you consistently lose.</li>
</ul>
""",
"guides/what-is-an-approach-to-market.html": """
<h2>The short answer</h2>
<p>An approach to market (ATM) is the document set in which a government buyer tells suppliers what it wants to
buy, the rules of the process, and how responses will be evaluated. It is the tender. "ATM" is the Commonwealth
term; the states use tender, request for tender (RFT), request for quote (RFQ), expression of interest (EOI) and
similar names for the same idea.</p>
<h2>What is in it</h2>
<ul class="list">
<li><strong>Conditions of Participation</strong> — the procedural rules: how to ask a question, when responses
close, how late responses are handled, whether there will be a debrief, and what happens if the buyer wants to
negotiate.</li>
<li><strong>Statement of Requirement (SoR)</strong> — the description of the need and any performance measures
or service levels.</li>
<li><strong>Response Schedule</strong> — the forms you complete and the order they must be in. This is not a
suggestion; a response that ignores the schedule invites a non-compliant finding.</li>
<li><strong>Evaluation criteria and weightings</strong> — what the panel scores and by how much.</li>
<li><strong>Pricing schedule</strong> — the price structure the buyer wants, which may not be a single number
(day rates, unit rates, milestone payments, or a schedule of rates over a term).</li>
<li><strong>Conditions of Contract</strong> — the contract the winner will sign. Read it before you bid; a
condition you cannot accept is a reason to decline rather than a surprise later.</li>
</ul>
<h2>Open, selective, limited</h2>
<p>Commonwealth procurement methods are usually described as open (anyone can respond), selective (a shortlist is
invited), or limited (a small number of suppliers approached directly, in defined circumstances). The method is
normally stated in the ATM. If it says limited, there is no open competition to enter — check whether you are on
the arrangement it is drawing from.</p>
<h2>What a tender is not</h2>
<p>A tender is not a negotiation invitation and it is not a marketing exercise. The panel scores what is written
in your response against the published criteria. Anything that does not help a criterion score is, at best,
neutral and, at worst, something that makes a long response harder to read.</p>
<h2>After the close</h2>
<p>Most processes go through evaluation, a shortlist or clarification round, then award and a standstill or
notification period. Ask for a debrief whenever one is offered — it is the cheapest information you will ever get
about your own writing.</p>
""",
"guides/reading-government-contract-awards.html": """
<h2>Why award data is worth more than a tender alert</h2>
<p>A tender tells you what one entity wants this week. Contract award data tells you what the whole Commonwealth
actually buys, from whom, for how much, and for how long. Used properly it tells you where to aim before the
tender exists.</p>
<h2>Four questions it answers</h2>
<ul class="list">
<li><strong>Who buys what I sell?</strong> Filter the awards by category and read the buying entities that
appear repeatedly. Those are your real prospects; a portal search will not rank them for you.</li>
<li><strong>What does it cost?</strong> Published values show the price band for a service in a given agency and
period. If your quote is three times the band, you should know that before you write the response.</li>
<li><strong>Who is winning, and for how long?</strong> Supplier pages show incumbents and contract end dates.
An arrangement expiring in six months is the best lead you can get from public data.</li>
<li><strong>What language does the buyer use?</strong> Contract titles and descriptions use the buyer's own
wording for the service. Writing your capability statement in their words beats guessing at keywords.</li>
</ul>
<h2>How to read a contract notice without being misled</h2>
<p>Values are the contracted amount as published; a figure may cover a multi-year term, include options, or be
an estimate at the time of notice. A large contract number does not mean the whole contract was competed — some
notices are variations to an existing arrangement. Dates matter more than values: the period tells you when the
work is next likely to be available.</p>
<p>Records are published by the entity. Errors in the source appear here as errors, and some notices are thin —
a missing supplier name usually means the notice was published that way.</p>
<h2>Finding the patterns</h2>
<p>Open the agency page for a buyer you care about and sort by value. Read the last two years. Then open the
supplier pages of the top three winners and see where else they win. That is the map of your market, and it is
public.</p>
""",
"guides/contracts-expiring-soon.html": """
<h2>Why an end date is the most useful field on a contract notice</h2>
<p>Every contract notice on AusTender carries a period: a start date and an end date. The end date is the day the
current arrangement runs out. Long before that day an agency has to decide what happens next — extend, go back to
market, or change the way it buys. The buying usually starts six to eighteen months ahead of the end date, because
the agency has to define the requirement, get approval, and run the process before the old contract stops.</p>
<p>That makes published end dates the closest thing to a forward calendar of government work. You can read
<a href="../expiring.html">every Commonwealth contract ending in the next 12 months</a> on Tender Alarm, by month,
by category and by agency, and each contract page shows when that particular arrangement ends.</p>
<h2>How to work backwards from an end date</h2>
<ul class="list">
<li><strong>Pick the end date, then subtract.</strong> If a contract ends in September 2027, the approach to market
is likely to appear somewhere between roughly March and July 2027. That is when your capability statement and
references need to be ready.</li>
<li><strong>Check the holder.</strong> The incumbent has the advantage and usually the relationship. If the work is
being done well, expect an extension; if the agency has published a variation that stretches the term, the date
you are looking at is not the real deadline.</li>
<li><strong>Check the size and the method.</strong> A$40,000 of gardening services and a A$900M ICT panel are
bought in completely different ways. Small values often go to limited tenders and standing offers; large ones
attract a full open process with a long lead time.</li>
<li><strong>Look at the buyer's other contracts in your category.</strong> <a href="../expiring.html">The expiring
lists</a> grouped by <a href="../expiring/category/information-technology.html">category</a> and by
<a href="../expiring/agency/department-of-defence.html">agency</a> show what is coming out of contract at the same
buyer at the same time — which is how a single approach to market becomes a multi-year arrangement.</li>
</ul>
<h2>What an expiring contract does not tell you</h2>
<p>An end date is not an announcement. An agency can extend a contract, re-award it to the same supplier, or stop
buying the service altogether. A notice can also be superseded by a later variation without the earlier record
being withdrawn. Treat the date as a reason to research, not a promise that work is available.</p>
<p>Nor does the record say what the work was actually like, who the sub-contractors were, or how the agency scores
responses. That part you learn by reading the approach to market when it appears, and by talking to the buyer
before it does.</p>
<h2>A short routine</h2>
<p>Once a month, open the expiring page for the months six to twelve months out, filter to the categories you can
deliver, and write down the agencies that appear more than once. Then read each of those agencies' pages to see
what else they buy and who wins it. Two hours a month on that routine puts you ahead of every supplier waiting for
a portal email to arrive.</p>
""",
}
