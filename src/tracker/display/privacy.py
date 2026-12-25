"""The "Data and privacy" text: who receives which data of a visitor, why, for how long, and what the visitor can do.

The text is one structure that the front page turns into HTML and the dashboard
into Markdown, so the two never differ. This module has no Streamlit code: the
page builds without Streamlit. Each sentence is in English here, wrapped by
`i18n.gettext`, and has its French entry in the catalogue. Each claim comes from
the source that its link gives, or from the code of the project.
"""

import html
from collections.abc import Mapping
from dataclasses import dataclass

from tracker.addresses import PRIVACY_CONTACT, PRIVACY_CONTROLLER
from tracker.display.i18n import gettext

SOURCES_READ_ON = "2026-12-25"
"""The date on which the policies that the text cites were read, shown in the text."""

GDPR_ART_6 = "https://gdpr-info.eu/art-6-gdpr/"
GITHUB_PAGES_URL = "https://docs.github.com/en/pages/getting-started-with-github-pages/what-is-github-pages#data-collection"
GITHUB_PRIVACY_URL = "https://docs.github.com/en/site-policy/privacy-policies/github-general-privacy-statement"
GITHUB_BASIS_URL = f"{GITHUB_PRIVACY_URL}#lawful-bases-for-processing-personal-data-applicable-to-eea-and-uk-end-users"
GITHUB_DPF_URL = f"{GITHUB_PRIVACY_URL}#data-privacy-framework-dpf"
RENDER_DPA_URL = "https://render.com/dpa"
RENDER_DPF_URL = "https://render.com/changelog/render-achieves-certification-under-the-eu-us-data-privacy-framework"
OPENFREEMAP_URL = "https://openfreemap.org/privacy/"
PLOTLY_PRIVACY_URL = "https://plotly.com/privacy/"
CNIL_URL = "https://www.cnil.fr/sites/default/files/atoms/files/lignes_directrices_de_la_cnil_sur_les_cookies_et_autres_traceurs.pdf"
AUTHORITIES_URL = "https://www.edpb.europa.eu/about-edpb/about-edpb/members_en"
"""The addresses of the policies and the laws that the text cites."""


@dataclass(frozen=True)
class Link:
    """A link of a paragraph."""

    text: str
    """The words of the link."""
    url: str
    """The address of the link."""


@dataclass(frozen=True)
class Paragraph:
    """A paragraph: a sentence text with `{name}` marks, and the link of each mark."""

    text: str
    """The text, in the language of the session, with a `{name}` mark where a link goes."""
    links: Mapping[str, Link]
    """The link of each mark of the text."""


@dataclass(frozen=True)
class Section:
    """A titled run of paragraphs."""

    title: str
    paragraphs: tuple[Paragraph, ...]


def paragraph(text: str, **links: Link) -> Paragraph:
    """A paragraph of this text with these links, by the marks of the text."""
    return Paragraph(text, links)


def privacy_sections() -> tuple[Section, ...]:
    """The sections of the "Data and privacy" text, in the language of the session."""
    contact = Link(PRIVACY_CONTACT, f"mailto:{PRIVACY_CONTACT}")
    art_6 = Link(gettext("Art. 6(1)(f) GDPR"), GDPR_ART_6)
    return (
        Section(
            gettext("Who is responsible"),
            (
                paragraph(
                    gettext(
                        "The controller of the front page and of the dashboard is "
                        "{controller}, the GitHub user that maintains the project."
                    ),
                    controller=Link(
                        PRIVACY_CONTROLLER, f"https://github.com/{PRIVACY_CONTROLLER}"
                    ),
                ),
                paragraph(
                    gettext(
                        "To ask about your data or to use a right below, write to "
                        "{contact}. This address forwards to the controller. A message "
                        "is used only to answer it."
                    ),
                    contact=contact,
                ),
                paragraph(
                    gettext(
                        "The project keeps no data of its visitors itself. It has no "
                        "analytics, and the dashboard sends no usage statistics."
                    )
                ),
            ),
        ),
        Section(
            gettext("Who receives data when you visit"),
            (
                paragraph(
                    gettext(
                        "GitHub Pages serves the front page. GitHub logs and stores "
                        "the IP address of each visitor for security purposes "
                        "({source})."
                    ),
                    source=Link(
                        gettext("GitHub Pages, data collection"), GITHUB_PAGES_URL
                    ),
                ),
                paragraph(
                    gettext(
                        "GitHub gives as its basis that it processes data for "
                        "purposes in its legitimate interests, such as securing its "
                        "services ({basis}). For the transfer outside the EU, GitHub "
                        "complies with the EU-U.S. Data Privacy Framework "
                        "({framework}). The sources give no storage time for these "
                        "logs, so this text gives none."
                    ),
                    basis=Link(gettext("GitHub privacy statement"), GITHUB_BASIS_URL),
                    framework=Link(
                        gettext("GitHub, Data Privacy Framework"), GITHUB_DPF_URL
                    ),
                ),
                paragraph(
                    gettext(
                        "When a front page opens, it sends one request to the "
                        "dashboard server to start it. Render Services, Inc. hosts "
                        "the dashboard and receives the IP address of each request "
                        "to it, from the front page or from the dashboard. The "
                        "purpose is a fast start of the dashboard that the page "
                        "presents. The basis is the legitimate interest of the "
                        "controller ({basis})."
                    ),
                    basis=art_6,
                ),
                paragraph(
                    gettext(
                        "Render makes transfers outside the EEA under the Data "
                        "Privacy Framework or, if it does not apply, under the EU "
                        "standard contractual clauses ({dpa}). Render has been "
                        "certified under the framework since 6 January 2025 "
                        "({certification}). The sources give no storage time for "
                        "these logs, so this text gives none."
                    ),
                    dpa=Link(gettext("Render DPA, 6.2"), RENDER_DPA_URL),
                    certification=Link(gettext("Render changelog"), RENDER_DPF_URL),
                ),
                paragraph(
                    gettext(
                        "OpenFreeMap serves the map tiles of the front page and of "
                        "the map page of the dashboard. For the sites that use its "
                        "maps, it is an independent controller ({policy})."
                    ),
                    policy=Link(gettext("OpenFreeMap privacy"), OPENFREEMAP_URL),
                ),
                paragraph(
                    gettext(
                        "OpenFreeMap logs the time, the response status and size, "
                        "the referring page and the User-Agent of each request, with "
                        "no IP address and no URL. If a request fails, the error log "
                        "may include the IP address and the requested URL. If it "
                        "detects an attack or abuse, it may log IP addresses for a "
                        "time to investigate."
                    )
                ),
                paragraph(
                    gettext(
                        "OpenFreeMap uses this data only to run the service and keep "
                        "it secure, on the basis of its legitimate interest "
                        "({basis}). Its tile servers are hosted by Hetzner Online "
                        "GmbH in Germany and Finland, where all logs are stored. Its "
                        "website and tile service are delivered through Cloudflare, "
                        "which processes requests as its processor, with the EU "
                        "standard contractual clauses for transfers outside the "
                        "EEA. It deletes access and error logs after 7 days, and "
                        "security incident logs after the investigation, at most 30 "
                        "days."
                    ),
                    basis=art_6,
                ),
                paragraph(
                    gettext(
                        "The map page of the dashboard also loads a file of country "
                        "outlines from cdn.plot.ly to draw the country map. Plotly "
                        "Technologies Inc., based in Canada, runs this address and "
                        "receives the IP address of each such request. The basis is "
                        "the legitimate interest of the controller ({basis}). Plotly "
                        "says that it may transfer personal data to Canada, the "
                        "United States or other countries, for example under "
                        "standard contracts approved for this purpose, and that it "
                        "keeps data as long as the purposes of its collection need "
                        "({policy}). Its policy gives no storage time and does not "
                        "name this address, so this text gives none."
                    ),
                    basis=art_6,
                    policy=Link(gettext("Plotly privacy policy"), PLOTLY_PRIVACY_URL),
                ),
            ),
        ),
        Section(
            gettext("Cookies and stored values"),
            (
                paragraph(gettext("The front page stores nothing on your device.")),
                paragraph(
                    gettext(
                        "The dashboard stores the theme setting (System, Light or "
                        "Dark) in the local storage of your browser, under one key "
                        "for each page that you open, each starting with "
                        "stActiveTheme. These keys hold no identifier, and the "
                        "browser does not send them to the server. Of the theme, the "
                        "server receives only whether the page is light or dark, to "
                        "draw the charts in that theme."
                    )
                ),
                paragraph(
                    gettext(
                        "Streamlit, the framework of the dashboard, also sets one "
                        "cookie for the browser session: a random token that "
                        "protects the dashboard against requests from other sites "
                        "(XSRF). It is not used to follow you."
                    )
                ),
                paragraph(
                    gettext(
                        "The theme value needs no consent: the French data protection "
                        "authority considers that the trackers that personalise the "
                        "user interface can be regarded as exempt when this is an "
                        "intrinsic and expected part of the service ({deliberation})."
                    ),
                    deliberation=Link(
                        gettext("CNIL, deliberation 2020-091, point 49"), CNIL_URL
                    ),
                ),
            ),
        ),
        Section(
            gettext("Your rights"),
            (
                paragraph(
                    gettext(
                        "You can ask the controller for access to your data, for its "
                        "rectification or erasure, or for a restriction of its "
                        "processing, and you can object to the processing. Write to "
                        "{contact}. For the logs of GitHub, Render, OpenFreeMap and "
                        "Plotly, write to them: their policies are linked above."
                    ),
                    contact=contact,
                ),
                paragraph(
                    gettext(
                        "You can lodge a complaint with a supervisory authority "
                        "({authorities})."
                    ),
                    authorities=Link(
                        gettext("list of the authorities"), AUTHORITIES_URL
                    ),
                ),
            ),
        ),
        Section(
            gettext("Date of this text"),
            (
                paragraph(
                    gettext(
                        "The policies cited here were read on {date}. Each policy "
                        "can change later, and this text does not follow it."
                    ).format(date=SOURCES_READ_ON)
                ),
            ),
        ),
    )


def paragraph_html(item: Paragraph) -> str:
    """A paragraph as an HTML fragment: the text escaped, each mark replaced by its link."""
    links = {
        name: f'<a href="{html.escape(link.url)}">{html.escape(link.text)}</a>'
        for name, link in item.links.items()
    }
    return f"<p>{html.escape(item.text).format(**links)}</p>"


def paragraph_markdown(item: Paragraph) -> str:
    """A paragraph as Markdown: each mark replaced by its link."""
    links = {name: f"[{link.text}]({link.url})" for name, link in item.links.items()}
    return item.text.format(**links)
