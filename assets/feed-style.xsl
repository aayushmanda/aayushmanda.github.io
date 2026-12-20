<?xml version="1.0" encoding="UTF-8"?>
<xsl:stylesheet version="1.0"
                xmlns:xsl="http://www.w3.org/1999/XSL/Transform"
                xmlns:atom="http://www.w3.org/2005/Atom">
  <xsl:output method="html" version="1.0" encoding="UTF-8" indent="yes"/>
  <xsl:template match="/">
    <html lang="en">
      <head>
        <meta charset="utf-8"/>
        <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover"/>
        <meta name="color-scheme" content="light dark"/>
        <title><xsl:value-of select="/rss/channel/title"/> — RSS Feed</title>
        <style>
          * { box-sizing: border-box; }
          :root {
            color-scheme: light dark;
            --font: Optima, "Candara", "URW Classico", "Source Sans 3", -apple-system, BlinkMacSystemFont, sans-serif;
            --mono: ui-monospace, "SF Mono", SFMono-Regular, Menlo, Monaco, Consolas, monospace;
            --bg: #ffffff;
            --bg-elevated: #f5f7fb;
            --fg: #111318;
            --fg-muted: #4b5563;
            --border: #dce2ec;
            --accent: #1d5fd6;
            --accent-hover: #1448a8;
          }
          @media (prefers-color-scheme: dark) {
            :root {
              --bg: #101319;
              --bg-elevated: #171c25;
              --fg: #eef1f7;
              --fg-muted: #a1abc0;
              --border: #273042;
              --accent: #60a5fa;
              --accent-hover: #93c5fd;
            }
          }
          body {
            margin: 0;
            background: var(--bg);
            color: var(--fg);
            font-family: var(--font);
            font-size: 1.0625rem;
            line-height: 1.6;
          }
          .wrap {
            width: min(100% - 2.5rem, 760px);
            margin: 0 auto;
            padding: 2.25rem 0 4rem;
          }
          .banner {
            margin: 0 0 1.75rem;
            padding: 0.85rem 1.1rem;
            border: 1px solid var(--border);
            border-left: 2px solid var(--accent);
            border-radius: 2px;
            background: var(--bg-elevated);
            font-size: 0.96rem;
          }
          header {
            padding-bottom: 1.25rem;
            margin-bottom: 1.75rem;
            border-bottom: 1px solid var(--border);
          }
          h1 {
            margin: 0 0 0.4rem;
            font-size: clamp(1.5rem, 1.2rem + 1vw, 1.9rem);
            font-weight: 600;
            line-height: 1.2;
          }
          header p {
            margin: 0 0 0.65rem;
            color: var(--fg-muted);
          }
          a {
            color: var(--accent);
            font-weight: 500;
            text-decoration: underline;
            text-decoration-thickness: 1px;
            text-underline-offset: 2px;
          }
          a:hover { color: var(--accent-hover); }
          .item {
            margin-bottom: 1.65rem;
            padding-left: 0.7rem;
            margin-left: -0.7rem;
            border-left: 2px solid transparent;
          }
          .item:hover { border-left-color: var(--accent); }
          .item h2 {
            margin: 0 0 0.25rem;
            font-size: 1.16rem;
            font-weight: 600;
            line-height: 1.32;
          }
          .item h2 a {
            color: var(--fg);
            text-decoration: none;
          }
          .item h2 a:hover {
            color: var(--accent);
            text-decoration: underline;
          }
          .meta {
            margin: 0 0 0.4rem;
            font-family: var(--mono);
            font-size: 0.8rem;
            color: var(--fg-muted);
          }
          .desc {
            margin: 0;
            color: var(--fg-muted);
            font-size: 0.98rem;
          }
        </style>
      </head>
      <body>
        <main class="wrap">
          <div class="banner">
            <strong>This is an RSS feed.</strong> Subscribe by copying this page's URL into your feed reader.
          </div>
          <header>
            <h1><xsl:value-of select="/rss/channel/title"/></h1>
            <p><xsl:value-of select="/rss/channel/description"/></p>
            <a>
              <xsl:attribute name="href">
                <xsl:value-of select="/rss/channel/link"/>
              </xsl:attribute>
              Visit website &#x2192;
            </a>
          </header>
          <xsl:for-each select="/rss/channel/item">
            <article class="item">
              <h2>
                <a>
                  <xsl:attribute name="href">
                    <xsl:value-of select="link"/>
                  </xsl:attribute>
                  <xsl:value-of select="title"/>
                </a>
              </h2>
              <p class="meta">
                <xsl:value-of select="substring(pubDate, 1, 16)"/>
              </p>
              <xsl:if test="description">
                <p class="desc"><xsl:value-of select="description"/></p>
              </xsl:if>
            </article>
          </xsl:for-each>
        </main>
      </body>
    </html>
  </xsl:template>
</xsl:stylesheet>
