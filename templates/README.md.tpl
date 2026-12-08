<a href="https://anolilab.com"><img src="img/hero.svg" width="100%" alt="Hi, I'm Daniel. Full-stack and AI engineer from Germany, founder of Anolilab. I build web and AI products, and the open-source tools other developers ship with."></a>

<p>
  <a href="https://anolilab.com"><img src="img/btn-site.svg" height="40" alt="anolilab.com"></a>
  <a href="https://www.linkedin.com/in/danielbannert"><img src="img/btn-linkedin.svg" height="40" alt="LinkedIn"></a>
  <a href="https://twitter.com/_prisis_"><img src="img/btn-x.svg" height="40" alt="X @_prisis_"></a>
  <a href="https://github.com/sponsors/prisis"><img src="img/btn-sponsor.svg" height="40" alt="Sponsor me on GitHub"></a>
</p>

<img src="img/stats.svg" width="100%" alt="My GitHub numbers">

<p><a href="https://github.com/anolilab/lunora"><img src="img/project-lunora.svg" width="33%" alt="Lunora: type-safe, real-time backend on your own Cloudflare account"></a><a href="https://github.com/visulima/visulima"><img src="img/project-visulima.svg" width="33%" alt="Visulima: 60+ TypeScript packages for Node.js"></a><a href="https://github.com/anolilab/semantic-release"><img src="img/project-msr.svg" width="33%" alt="multi-semantic-release: semantic-release for monorepos"></a></p>

<img src="img/heatmap.svg" width="100%" alt="Contributions per day, last 6 months">
<img src="img/months.svg" width="100%" alt="Contributions per month, last 12 months">
<img src="img/now.svg" width="100%" alt="What I'm working on now">

<a href="https://anolilab.com/contact"><img src="img/callout.svg" width="100%" alt="Work with me at Anolilab: you talk to the developer who writes your code. Book a free call."></a>

### Recent activity
{{range recentContributions 5}}
- [{{.Repo.Name}}]({{.Repo.URL}}): {{.Repo.Description}} ({{humanize .OccurredAt}})
{{- end}}

### Latest releases I've contributed to
{{range recentReleases 5}}
- [{{.Name}}]({{.URL}}) ([{{.LastRelease.TagName}}]({{.LastRelease.URL}}), {{humanize .LastRelease.PublishedAt}})
{{- end}}

### Sponsors

Lunora, Visulima, packem and multi-semantic-release are free and maintained in my spare time. If your team ships with them, [sponsoring me](https://github.com/sponsors/prisis) keeps them maintained.

Use one of my projects? Tell me what works and what doesn't. Open an issue, or mail [d.bannert@anolilab.de](mailto:d.bannert@anolilab.de).

<p align="center"><sub>Drawn in the <a href="https://anolilab.com">anolilab.com</a> style · numbers redrawn every night by a GitHub Action</sub></p>
