# NEO Help Centre

The customer-facing help guide for NEO, built with [MkDocs](https://www.mkdocs.org/) and the [Material](https://squidfunk.github.io/mkdocs-material/) theme and hosted free on GitHub Pages.

## Editing content

Pages are Markdown files in `docs/`. The menu is set by `nav:` in `mkdocs.yml`. Every merge to `main` rebuilds and publishes the site automatically.

To preview locally:

```bash
pip install -r requirements.txt
mkdocs serve   # then open http://127.0.0.1:8000
```

## One-time setup

### 1. Turn on GitHub Pages

1. Go to the repo's **Settings > Pages**.
2. Under **Build and deployment > Source**, choose **GitHub Actions**.
3. Merge to `main` (or run the "Deploy help site" workflow from the **Actions** tab). The site appears at `https://minhokim-cfworks.github.io/neo-help-guide/`.

### 2. Support email

The support email (support@neoclaiming.com.au) is set in `docs/contact/index.md`.

### 3. Tawk.to live chat

1. In Tawk.to, open **Administration > Channels > Chat Widget** and copy the widget link, which looks like `https://embed.tawk.to/<PROPERTY_ID>/<WIDGET_ID>`.
2. Paste the two values into `tawk_property_id` and `tawk_widget_id` under `extra:` in `mkdocs.yml`.

The chat bubble only appears once both are set.

## Custom domain (later)

To serve the site at something like `help.cfworks.com.au`:

1. At your DNS provider, add a **CNAME** record: name `help`, value `minhokim-cfworks.github.io`.
2. Add a file `docs/CNAME` containing just `help.cfworks.com.au` (so it survives every deploy).
3. In **Settings > Pages**, enter `help.cfworks.com.au` as the custom domain and tick **Enforce HTTPS** once the certificate is issued.
4. Set `site_url: https://help.cfworks.com.au/` in `mkdocs.yml`.
5. In Tawk.to, add the new domain to the widget's allowed sites if you've restricted them.

## Moving to Cloudflare Pages (optional)

Connect this repo in Cloudflare Pages with build command `pip install -r requirements.txt && mkdocs build` and output directory `site`. Then delete `.github/workflows/deploy.yml` and point the DNS at Cloudflare instead.
