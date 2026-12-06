# JournalScout beta: tester guide

Thank you for testing JournalScout (version 0.3.0 beta)! JournalScout is a Chrome
extension. When you look at a journal online, it tells you whether that journal charges
authors a publishing fee, called an **APC** (article processing charge).

## Install it (about 2 minutes)

1. **Unzip** `JournalScout-beta.zip`: right-click it and choose **Extract All**. You get a
   folder with this guide and a folder called **JournalScout**.
   Keep that folder: Chrome runs JournalScout from it, so don't delete or move it.
2. In Chrome, type **chrome://extensions** in the address bar and press Enter.
3. Switch on **Developer mode** (top right corner).
4. Click **Load unpacked** and choose the **JournalScout** folder (the one that contains
   `manifest.json`).
5. Click the puzzle-piece icon next to the address bar and **pin JournalScout**, so its
   icon is always visible.

When Chrome starts, it may warn about "developer mode extensions". That is normal for a
beta: just close the warning and keep the extension.

## What the badge means

A small label appears on the JournalScout icon. Click the icon for details.

| Badge | Meaning |
| --- | --- |
| green **FREE** | Free to publish: no APC and no other fees |
| amber **FEE** | No APC, but other fees (for example, submission or page charges) |
| amber **$** | Charges an APC. The popup shows the amount |
| blue **SUB** | Subscription journal: you can publish for free. Paying a fee is optional and makes your article open access |
| grey **?** | Fee not known, or the journal is not in our data. Check the journal's own website |
| no badge | No journal found on this page |

## Where it works

- **Automatically** on these 11 publisher sites: ScienceDirect, Springer, Nature,
  IEEE Xplore, MDPI, Wiley, Taylor & Francis, Frontiers, PLOS, SAGE and DOAJ.
- **On any other journal site** (for example, university journals): click the
  JournalScout icon and it checks the page you're on.
- **Anywhere:** type an ISSN (a journal's ID number, like 1932-6203) into the search box
  in the popup.

Good pages to try: a PLOS ONE article, a ScienceDirect journal page, a Springer journal
page, and a journal you have published in or want to publish in.

JournalScout only reads the page you are looking at. It sends nothing to anyone: all its
data is inside the extension. The fee data comes from DOAJ and OpenAlex and may be out of
date, so please always check fees on the journal's own website before you submit.

## Please tell us

For each journal you try, please note the **web address** and answer these 3 questions:

1. **Was the journal detected correctly?** Did the popup show the right journal name?
2. **Was the fee status right?** Is the badge (FREE, FEE, $, SUB or ?) and the amount
   correct, as far as you know?
3. **What was confusing or missing?** Anything at all: words, colours, a site where
   nothing happened, or something you wished it showed.

Send your answers to the person who gave you JournalScout. A screenshot of the popup
helps a lot. Thank you!
