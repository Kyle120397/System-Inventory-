# Architecture diagram exports

The editable Mermaid sources live in `docs/DEVELOPMENT_GUIDE.md`.
These SVG files are readable exports for viewers that do not render Mermaid:

- [System request flow](system-flow.svg)
- [Records category rendering](records-list-flow.svg)
- [Records editing](records-edit-flow.svg)

Edit the guide's Mermaid blocks first, then re-export the corresponding SVG
using a Mermaid-capable editor or renderer. Keep the text definition and export
consistent. These documentation assets are not application static assets and
are not loaded by Django or `collectstatic`.
