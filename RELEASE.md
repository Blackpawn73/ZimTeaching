## HoverEdit 0.11.3 Beta — Rich Previews for Zim Desktop Wiki

Jump straight to a slide or PDF page from a Zim note. HoverEdit also previews images, local HTML, CSV and TSV tables, text files and Markdown source. **Tools → Prepare presentation** checks links and prepares selected previews for use in ZimSlides.

### Choose a download

- **HoverEdit-0.11.3-plugin-only.zip** updates HoverEdit alone. Keep your existing ZimFold and ZimSlides folders.
- **ZimTeachingPlugins-0.1.0-beta.2.zip** includes all three plugins. ZimFold 0.6.0 and ZimSlides 0.4.2 are unchanged.
- **ZimTeachingDemos-0.1.0-beta.2.zip** includes the new **LectureLab** notebook. Open its Home page and hover over **Jump to slide 2**. The missing PDF is intentional so you can see how the preparation report flags a broken link. Open **Web examples** for the optional Wikipedia lesson.
- Individual ZimFold and ZimSlides downloads and **SHA256SUMS.txt** are also available. The source archives are for development.

Back up your notebook, quit Zim completely and replace the old plugin folder. See the [installation guide and optional tools](https://github.com/Blackpawn73/ZimTeaching/tree/v0.1.0-beta.2#installation) for details.

### Before presenting

PDF rendering requires Poppler. PowerPoint slide images also need LibreOffice Impress. Only preview trusted decks. Conversion runs locally under your account. Static slides may differ from PowerPoint. Some decks show text only.

Hovering over a website sends no request. Choosing **Fetch preview**, refreshing or explicitly preparing the site sends its URL, including any query, to the destination. Up to three images may load. Wikipedia can also contact Wikimedia. The reader shows a static excerpt and uses the first 1 MiB of long pages. It does not run JavaScript or use browser cookies. Keep Zim open to reuse prepared previews.

We tested the upgrade from HoverEdit 0.9.5 and the new previews with Zim 0.76.3 on Linux/X11. Feedback on Windows, Wayland and projector setups is welcome. [Report an issue](https://github.com/Blackpawn73/ZimTeaching/issues) with your OS, Zim version and steps to reproduce. Please remove private paths and notebook content first.
