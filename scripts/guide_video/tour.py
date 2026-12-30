"""The guide's video: what is said and what happens on the screen meanwhile. Keep it in step with the app and with web/src/HelpPage.tsx."""

SAY = {
    "welcome": "Welcome to IntroSynth. It reads the introductions of your research papers, checks their citations, and helps you to write a cited introduction of your own. This tour shows every step.",
    "first": "On the first start, the app installs its reading tools by itself. That takes about fifteen minutes, and you don't have to do anything.",
    "project": "Everything begins with a project. A project is one folder of PDFs on the same topic. Press Choose folder, and look for your folder.",
    "create": "The app counts the PDFs in it. Here there are four. Press Use this folder, and then Create project. Your PDFs are never changed, moved or uploaded.",
    "start": "Now press Start. The app reads every introduction, links each citation to its reference, and looks up the reference details online.",
    "wait": "We skip the waiting here. These four papers take about a minute. A large folder takes longer, but you can review finished papers meanwhile.",
    "lists": "The papers are sorted into lists. Ready means that the app has no doubts. To review means that it wants you to look.",
    "review": "Let's open the paper to review. The PDF is on the left, and the introduction that the app has read is on the right. Compare the two.",
    "citation": "Every citation is a button. Click one, and you see the work that it stands for, with its full details.",
    "amber": "An amber citation needs your help. This paper cites number seven, but its list ends at four. The sentence speaks of the same review as the one before.",
    "choose": "So we open the whole list, tick reference three, and save the choice.",
    "right": "If the text has a mistake, press Edit and correct it. If everything is right, press Looks right.",
    "new": "Now all papers are ready, and we can write. Press New drafts.",
    "describe": "First, describe your paper: the topic, your contributions, and what to stress. The more you say here, the better the draft becomes.",
    "size": "Choose how many drafts you want, and how long they should be.",
    "online": "Then choose who writes. Online models cost money, and the app shows the price before you start. For these, you need a key from OpenRouter, which you enter once in the settings.",
    "local": "Or choose a model on this computer. It is free and sends nothing over the internet, but it needs a good graphics card. We take the small one, Gemma.",
    "write": "Press Write. After the writing, the app checks every citation against your papers. Sentences that are too close to a source are written anew.",
    "waiting": "This takes a few minutes, so we skip the waiting again.",
    "draft": "Here is the draft. Models make mistakes, so always check it. Issues, above the text, lists what you should look at.",
    "source": "Click a citation in the draft, and the app shows what your papers say about that work, with the PDF beside it.",
    "change": "Do you want something to be different? Use the box below the draft. To change only a part, select it with the mouse, and say what you want.",
    "changing": "The app makes a new version, and keeps the old one.",
    "changes": "The button Changes shows exactly what is different. You can go back to an earlier version at any time.",
    "references": "References lists all works that the draft cites. To use the draft, select the text, and copy it into your own document.",
    "help": "The question mark at the bottom left opens the help, with a detailed guide and a search box. And if you rest the mouse on a button, it tells you what it does.",
    "end": "One last thing. A draft is a starting point, not a finished text. Read it, check the sources, and make it your own. Good luck with your paper! This is the end of the IntroSynth tutorials.",
}

REQUEST = """Write the introduction of a research paper on the subject of these papers.

Start with why bridge inspection matters. Compare the ways to find cracks in photographs, and lead to the research gap.

My paper's topic: finding cracks in bridge photographs with a small set of images.
My main contributions: a small public set of labelled bridge photographs, and a test of how many images a detector needs."""
CHANGE = "Say this more simply, in shorter sentences."


def tour(on, folder):
    """on: the recorder, which says a line, moves the mouse and clicks. Each `with on.say(...)` lasts at least as long as its line."""
    page = on.page
    with on.say("first"):
        on.wait(1.5)
        on.move(page.get_by_text("A project is one folder of papers"))
    with on.say("project"):
        on.wait(5.5)
        on.click(page.get_by_role("button", name="Choose folder"))
        on.wait(1.2)
        on.click(page.locator(".look li button", has_text=folder))
        on.picture("folder", page.locator("dialog.folders"))
    with on.say("create"):
        on.move(page.get_by_text("PDF files directly in this folder"))
        on.wait(3)
        on.click(page.get_by_role("button", name="Use this folder"))
        on.wait(1)
        on.click(page.get_by_role("button", name="Create project"))
    with on.say("start"):
        on.wait(0.4)
        on.click(page.get_by_role("button", name="Start", exact=True))
    with on.say("wait"):
        with on.fast(7):
            page.get_by_text("Step 3 of 3").wait_for(timeout=120_000)
            on.wait(2)
            on.picture("progress", page.locator("main .panel").first)
            page.wait_for_function("() => document.querySelector('.tabs') && !document.querySelector('main progress')", timeout=240_000)
    with on.say("lists"):
        on.move(page.locator(".papers h2", has_text="Ready"))
        on.wait(2.5)
        on.move(page.locator(".papers h2", has_text="To review"))
    with on.say("review"):
        on.click(page.locator(".papers a.paper", has_text="From Crack Detection"))
        on.wait(2)
        on.move(page.locator(".source, .review iframe").first)
        on.wait(2)
        on.move(page.locator(".intro article p").first)
        on.picture("review")
    with on.say("citation"):
        on.wait(1.5)
        on.click(page.locator("article .cite").nth(0))
    with on.say("amber"):
        on.click(page.locator("article .cite.unclear"))
        on.wait(4)
        on.move(page.locator(".details .flag"))
        on.picture("amber", page.locator(".intro"))
    with on.say("choose"):
        everything = page.locator(".details").get_by_role("button", name="Show all")
        if everything.count():
            on.click(everything)
        on.wait(0.5)
        on.click(page.locator(".details .options label", has_text="[3]").locator("input"))
        on.wait(0.5)
        on.click(page.get_by_role("button", name="Save choice"))
    with on.say("right"):
        on.move(page.get_by_role("button", name="Edit", exact=True))
        on.wait(3.6)
        on.click(page.get_by_role("button", name="Looks right", exact=True))
    with on.say("new"):
        on.wait(1.5)
        on.click(page.locator(".papers a.overview", has_text="New drafts"))
    with on.say("describe"):
        on.click(page.locator(".draft textarea"))
        on.write(REQUEST, 11)
    with on.say("size"):
        on.move(page.locator(".options-row select").nth(0))
        on.wait(0.6)
        page.locator(".options-row select").nth(0).select_option("1")
        on.wait(1.2)
        on.move(page.locator(".options-row select").nth(1))
        on.wait(0.6)
        page.locator(".options-row select").nth(1).select_option("500")
        on.picture("request", page.locator(".panel.draft"))
    with on.say("online"):
        on.scroll(page.get_by_text("Who writes?"))
        on.move(page.get_by_role("button", name="Online model"))
        on.wait(2)
        on.scroll(page.locator(".models"))
        on.move(page.locator(".models tbody tr").nth(1))
        on.picture("models", page.locator(".panel", has=page.locator(".models")))
        on.move(page.locator(".panel h2", has_text="Total cost"))
    with on.say("local"):
        on.click(page.get_by_role("button", name="Model on this computer"))
        on.wait(6)
        on.click(page.locator("label", has_text="Gemma").locator("input"))
    with on.say("write"):
        button = page.get_by_role("button", name="Write 1 draft on this computer")
        on.scroll(button)
        on.wait(0.5)
        on.click(button)
    with on.say("waiting"):
        with on.fast(5):
            on.finished()
    with on.say("draft"):
        on.wait(3)
        on.move(page.locator(".tools button", has_text="Issues").or_(page.locator(".scroll h1")).first)
    with on.say("source"):
        cite = page.locator(".scroll article .cite:not([data-tip*='Sample Paper'])").first  # a work that the papers cite, not one of them
        on.scroll(cite)
        on.click(cite)
        on.wait(2.5)
        on.move(page.locator(".details .says li, .details p").first)
        on.picture("draft")
    with on.say("change"):
        on.click(page.locator(".details").get_by_role("button", name="Close"))
        on.wait(2.5)
        on.select(page.locator("[data-sentence='1']"))
        on.click(page.locator(".follow textarea"))
        on.write(CHANGE, 3)
        page.wait_for_selector(".follow select", timeout=30_000)
        on.picture("change", page.locator(".intro"))
    with on.say("changing"):
        on.move(page.locator(".follow select"))
        page.locator(".follow select").select_option("local/gemma4-e4b")
        before = page.evaluate("location.hash")
        on.click(page.locator(".follow button.main"))
        page.wait_for_function("(old) => location.hash !== old", arg=before, timeout=30_000)
        with on.fast(1.5):
            on.finished()
    with on.say("changes"):
        on.click(page.get_by_role("button", name="Changes", exact=True))
        on.wait(0.5)
        on.scroll(page.locator("article ins").first)
        on.wait(3)
        on.picture("changes", page.locator(".intro"))
        on.move(page.locator(".tools select"))
    with on.say("references"):
        on.click(page.get_by_role("button", name="References"))
        on.wait(4)
        on.click(page.locator(".switch").get_by_role("button", name="Draft", exact=True))
    with on.say("help"):
        on.click(page.locator(".help-link"))
        on.wait(4)
        on.move(page.locator(".help nav a", has_text="Your first project"))
        on.click(page.locator(".help nav a", has_text="Your first project"))
        on.wait(1)
        on.move(page.get_by_placeholder("Search in the help"))
        on.wait(2)
        on.move(page.locator(".head button.plain").first)
