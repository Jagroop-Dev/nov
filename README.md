# EPUB light novel source on GitHub Pages

1. Create a new GitHub repository and copy this folder's contents into it.
2. In the repository, go to **Settings → Pages → Source** and choose **GitHub Actions**.
3. Put your `.epub` files in `epubs/` and push. The workflow builds the site and deploys it.
4. In Kamome, go to **Settings → Browse → Light novel plugin repositories → Add repository** and enter
   `https://<user>.github.io/<repo>/plugins.min.json`. Install the source from the Extensions tab.

The title, author, description, genres and cover come from each EPUB's metadata. To override any of them,
add `epubs/<same name>.json`, for example:

```json
{ "summary": "Better blurb", "genres": ["Fantasy", "Isekai"], "status": "Ongoing" }
```

Chapter names come from the EPUB's table of contents, then from the chapter's first heading.

To build locally: `python build.py https://<user>.github.io/<repo>/`. The output goes to `site/`.

Limits: each file must be under 100 MB, and the published site must stay under 1 GB with about
100 GB of traffic a month. Text is tiny, so these limits are mostly about images.
