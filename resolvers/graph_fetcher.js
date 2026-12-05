/**
 * Teamwork Graph Fetcher
 *
 * Fetches real data from Atlassian APIs via Forge and builds
 * a graph of related content for a given issue.
 *
 * Uses:
 *   - api.asApp().requestJira() for Jira REST API
 *   - api.asApp().requestConfluence() for Confluence REST API
 *
 * Returns:
 *   { nodes: [...], edges: [...] }
 */

import api, { route } from '@forge/api';

// ============================================================================
// TEXT CONVERSION UTILITIES
// ============================================================================

/**
 * Converts Jira ADF (Atlassian Document Format) to plain text.
 * Jira descriptions and comments use ADF, not HTML.
 */
function adfToPlainText(adf) {
  if (!adf) return '';
  if (typeof adf === 'string') return adf;

  let text = '';
  function walk(node) {
    if (!node) return;
    if (node.text) text += node.text;
    if (node.type === 'hardBreak') text += '\n';
    if (node.type === 'paragraph' || node.type === 'heading') text += '\n';
    if (node.content && Array.isArray(node.content)) {
      node.content.forEach(walk);
    }
  }
  walk(adf);
  return text.trim();
}

/**
 * Converts Confluence storage format (XHTML-like) to plain text.
 */
function storageToPlainText(storage) {
  if (!storage || !storage.value) return '';
  return storage.value
    .replace(/<ac:structured-macro[^>]*>[\s\S]*?<\/ac:structured-macro>/g, ' ')
    .replace(/<[^>]+>/g, ' ')
    .replace(/&nbsp;/g, ' ')
    .replace(/&amp;/g, '&')
    .replace(/&lt;/g, '<')
    .replace(/&gt;/g, '>')
    .replace(/&quot;/g, '"')
    .replace(/\s+/g, ' ')
    .trim();
}

// ============================================================================
// CONFLUENCE LINK EXTRACTION
// ============================================================================

/**
 * Extracts Confluence page IDs mentioned in text.
 * Matches patterns like:
 *   - /wiki/spaces/SPACE/pages/12345
 *   - /wiki/spaces/SPACE/pages/12345/Page+Title
 */
function extractConfluenceLinks(text) {
  if (!text) return [];
  const pattern = /\/wiki\/spaces\/(\w+)\/pages\/(\d+)/g;
  const links = [];
  const seen = new Set();
  let match;

  while ((match = pattern.exec(text)) !== null) {
    const pageId = match[2];
    if (!seen.has(pageId)) {
      seen.add(pageId);
      links.push({
        pageId: pageId,
        spaceKey: match[1],
      });
    }
  }
  return links;
}

// ============================================================================
// JIRA ISSUE FETCHING
// ============================================================================

/**
 * Fetches a Jira issue with full details.
 */
async function fetchJiraIssue(issueKey) {
  try {
    const response = await api.asApp().requestJira(
      route`/rest/api/3/issue/${issueKey}?fields=summary,description,comment,issuelinks,status,assignee,reporter,created,updated`
    );

    if (!response.ok) {
      console.warn(`Failed to fetch issue ${issueKey}: ${response.status}`);
      return null;
    }

    const data = await response.json();

    // Extract description text
    const descriptionText = adfToPlainText(data.fields.description);

    // Extract comments
    const comments = (data.fields.comment?.comments || []).map(c => ({
      id: c.id,
      author: c.author?.displayName || 'Unknown',
      body: adfToPlainText(c.body),
      created: c.created,
    }));

    // Combine description + comments for link extraction
    const allText = [descriptionText, ...comments.map(c => c.body)].join('\n');

    return {
      id: data.id,
      key: data.key,
      type: 'jira',
      title: data.fields.summary || '',
      content: descriptionText,
      url: `/browse/${data.key}`,
      status: data.fields.status?.name || '',
      assignee: data.fields.assignee?.displayName || null,
      created: data.fields.created,
      updated: data.fields.updated,
      issueLinks: data.fields.issuelinks || [],
      comments: comments,
      allText: allText,  // For link extraction
    };
  } catch (error) {
    console.error(`Error fetching Jira issue ${issueKey}:`, error);
    return null;
  }
}

// ============================================================================
// CONFLUENCE PAGE FETCHING
// ============================================================================

/**
 * Fetches a Confluence page with content and attachments.
 */
async function fetchConfluencePage(pageId) {
  try {
    const response = await api.asApp().requestConfluence(
      route`/rest/api/content/${pageId}?expand=body.storage,children.attachment,space`
    );

    if (!response.ok) {
      console.warn(`Failed to fetch Confluence page ${pageId}: ${response.status}`);
      return null;
    }

    const data = await response.json();

    // Extract content text
    const contentText = storageToPlainText(data.body?.storage);

    // Extract image attachments
    const attachments = (data.children?.attachment?.results || [])
      .filter(att => att.metadata?.mediaType?.startsWith('image/'))
      .map(att => ({
        id: `att-${att.id}`,
        name: att.title,
        mimeType: att.metadata?.mediaType || 'image/png',
        url: att._links?.download || '',
      }));

    return {
      id: `conf-${data.id}`,
      originalId: data.id,
      type: 'confluence',
      title: data.title || '',
      content: contentText,
      url: data._links?.webui || `/wiki${data._links?.base || ''}/pages/${data.id}`,
      spaceKey: data.space?.key || '',
      attachments: attachments,
      created: data.history?.createdDate,
      updated: data.version?.when,
    };
  } catch (error) {
    console.error(`Error fetching Confluence page ${pageId}:`, error);
    return null;
  }
}

// ============================================================================
// GRAPH BUILDING
// ============================================================================

/**
 * Builds the Teamwork Graph for a given issue.
 *
 * Process:
 *   1. Fetch the main issue
 *   2. Extract Confluence page mentions from description + comments
 *   3. Fetch linked Jira issues (1 level deep)
 *   4. Fetch mentioned Confluence pages
 *   5. Build nodes and edges
 */
export async function fetchTeamworkGraph(issueKey) {
  console.log(`[GraphFetcher] Building graph for ${issueKey}`);

  const nodes = [];
  const edges = [];
  const seenNodes = new Set();

  // --------------------------------------------------------------------------
  // Step 1: Fetch the main issue
  // --------------------------------------------------------------------------
  const mainIssue = await fetchJiraIssue(issueKey);
  if (!mainIssue) {
    console.error(`[GraphFetcher] Could not fetch main issue ${issueKey}`);
    return { nodes: [], edges: [] };
  }

  nodes.push({
    id: mainIssue.id,
    type: mainIssue.type,
    title: mainIssue.title,
    url: mainIssue.url,
    content: mainIssue.content,
    status: mainIssue.status,
    assignee: mainIssue.assignee,
    created: mainIssue.created,
    updated: mainIssue.updated,
    attachments: [],
  });
  seenNodes.add(mainIssue.id);

  // --------------------------------------------------------------------------
  // Step 2: Extract Confluence page mentions
  // --------------------------------------------------------------------------
  const confluenceLinks = extractConfluenceLinks(mainIssue.allText);
  console.log(`[GraphFetcher] Found ${confluenceLinks.length} Confluence page mentions`);

  // --------------------------------------------------------------------------
  // Step 3: Fetch linked Jira issues
  // --------------------------------------------------------------------------
  const linkedIssueKeys = new Set();
  for (const link of mainIssue.issueLinks) {
    const linkedIssue = link.outwardIssue || link.inwardIssue;
    if (linkedIssue && linkedIssue.key) {
      linkedIssueKeys.add(linkedIssue.key);
    }
  }

  console.log(`[GraphFetcher] Found ${linkedIssueKeys.size} linked issues`);

  // Fetch linked issues in parallel (with concurrency limit)
  const linkedIssues = await Promise.all(
    Array.from(linkedIssueKeys).slice(0, 10).map(key => fetchJiraIssue(key))
  );

  for (const linkedIssue of linkedIssues) {
    if (!linkedIssue || seenNodes.has(linkedIssue.id)) continue;

    nodes.push({
      id: linkedIssue.id,
      type: linkedIssue.type,
      title: linkedIssue.title,
      url: linkedIssue.url,
      content: linkedIssue.content,
      status: linkedIssue.status,
      assignee: linkedIssue.assignee,
      created: linkedIssue.created,
      updated: linkedIssue.updated,
      attachments: [],
    });
    seenNodes.add(linkedIssue.id);

    // Add edge
    const linkInfo = mainIssue.issueLinks.find(l =>
      (l.outwardIssue?.key === linkedIssue.key) || (l.inwardIssue?.key === linkedIssue.key)
    );
    const edgeType = linkInfo?.type?.outward || linkInfo?.type?.inward || 'relates_to';

    edges.push({
      source: mainIssue.id,
      target: linkedIssue.id,
      type: edgeType,
      weight: 0.7,
    });
  }

  // --------------------------------------------------------------------------
  // Step 4: Fetch Confluence pages
  // --------------------------------------------------------------------------
  const confluencePages = await Promise.all(
    confluenceLinks.slice(0, 10).map(link => fetchConfluencePage(link.pageId))
  );

  for (const page of confluencePages) {
    if (!page || seenNodes.has(page.id)) continue;

    nodes.push({
      id: page.id,
      type: page.type,
      title: page.title,
      url: page.url,
      content: page.content,
      spaceKey: page.spaceKey,
      created: page.created,
      updated: page.updated,
      attachments: page.attachments,
    });
    seenNodes.add(page.id);

    // Add edge from main issue to page
    edges.push({
      source: mainIssue.id,
      target: page.id,
      type: 'mentions',
      weight: 0.9,
    });

    // Add edges for attachments (images)
    for (const attachment of page.attachments) {
      nodes.push({
        id: attachment.id,
        type: 'attachment',
        title: attachment.name,
        url: attachment.url,
        mimeType: attachment.mimeType,
      });
      seenNodes.add(attachment.id);

      edges.push({
        source: page.id,
        target: attachment.id,
        type: 'has_attachment',
        weight: 0.5,
      });
    }
  }

  console.log(`[GraphFetcher] Built graph: ${nodes.length} nodes, ${edges.length} edges`);

  return { nodes, edges };
}