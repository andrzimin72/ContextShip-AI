import React, { useCallback, useEffect, useRef, useState } from 'react';
import { invoke, view } from '@forge/bridge';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';

// ============================================================================
// DESIGN TOKENS — Atlassian-inspired, no UI Kit dependency
// ============================================================================
const T = {
  blue: '#0C66E4',
  blueBg: '#E9F2FF',
  green: '#216E4E',
  greenBg: '#DCFFF1',
  yellow: '#7F5F01',
  yellowBg: '#FFF7D6',
  red: '#AE2E24',
  redBg: '#FFECEB',
  purple: '#5E4DB2',
  purpleBg: '#EAE6FF',
  text: '#172B4D',
  subtle: '#44546F',
  faint: '#6B778C',
  border: '#091E4224',
  surface: '#FFFFFF',
  sunken: '#F7F8F9',
  radius: 6,
  mono: 'ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace',
};

const S = {
  card: {
    background: T.surface,
    border: `1px solid ${T.border}`,
    borderRadius: T.radius,
    padding: 12,
  },
  sunken: {
    background: T.sunken,
    border: `1px solid ${T.border}`,
    borderRadius: T.radius,
    padding: 12,
  },
  label: {
    fontSize: 11,
    fontWeight: 700,
    color: T.subtle,
    letterSpacing: 0.4,
    textTransform: 'uppercase',
  },
  body: { fontSize: 13, lineHeight: 1.6, color: T.text },
  small: { fontSize: 12, color: T.subtle },
  textarea: {
    width: '100%',
    boxSizing: 'border-box',
    minHeight: 64,
    padding: 8,
    border: `1px solid ${T.border}`,
    borderRadius: 4,
    fontSize: 13,
    fontFamily: 'inherit',
    color: T.text,
    resize: 'vertical',
  },
  input: {
    width: '100%',
    boxSizing: 'border-box',
    padding: 8,
    border: `1px solid ${T.border}`,
    borderRadius: 4,
    fontSize: 13,
    fontFamily: 'inherit',
    color: T.text,
  },
  linkBtn: {
    background: 'none',
    border: 'none',
    padding: 0,
    color: T.blue,
    cursor: 'pointer',
    fontSize: 12,
    fontWeight: 600,
  },
  overlay: {
    position: 'fixed',
    inset: 0,
    background: 'rgba(9, 30, 66, 0.54)',
    zIndex: 2000,
    overflowY: 'auto',
    padding: 20,
  },
  modal: {
    maxWidth: 720,
    margin: '20px auto',
    background: T.surface,
    borderRadius: 8,
    padding: 20,
    boxShadow: '0 12px 28px rgba(9, 30, 66, 0.2)',
  },
};

// ============================================================================
// PRIMITIVES
// ============================================================================
const Badge = ({ children, tone = 'neutral' }) => {
  const tones = {
    neutral: { bg: T.sunken, fg: T.subtle },
    info: { bg: T.blueBg, fg: T.blue },
    success: { bg: T.greenBg, fg: T.green },
    warning: { bg: T.yellowBg, fg: T.yellow },
    danger: { bg: T.redBg, fg: T.red },
    purple: { bg: T.purpleBg, fg: T.purple },
  };
  const c = tones[tone] || tones.neutral;
  return (
    <span
      style={{
        display: 'inline-block',
        background: c.bg,
        color: c.fg,
        borderRadius: 3,
        padding: '2px 6px',
        fontSize: 11,
        fontWeight: 700,
        lineHeight: '16px',
        whiteSpace: 'nowrap',
      }}
    >
      {children}
    </span>
  );
};

const Button = ({ children, onClick, disabled, tone = 'default', type = 'button', style = {} }) => {
  const tones = {
    primary: { bg: T.blue, fg: '#fff', border: 'transparent' },
    default: { bg: T.surface, fg: T.text, border: T.border },
    subtle: { bg: 'transparent', fg: T.subtle, border: 'transparent' },
    danger: { bg: T.redBg, fg: T.red, border: 'transparent' },
    warning: { bg: T.yellowBg, fg: T.yellow, border: 'transparent' },
  };
  const c = tones[tone] || tones.default;
  return (
    <button
      type={type}
      onClick={onClick}
      disabled={disabled}
      style={{
        background: c.bg,
        color: c.fg,
        border: `1px solid ${c.border}`,
        borderRadius: 4,
        padding: '6px 12px',
        fontSize: 13,
        fontWeight: 600,
        cursor: disabled ? 'not-allowed' : 'pointer',
        opacity: disabled ? 0.5 : 1,
        ...style,
      }}
    >
      {children}
    </button>
  );
};

const Spinner = ({ size = 16 }) => (
  <span
    style={{
      display: 'inline-block',
      width: size,
      height: size,
      border: `2px solid ${T.border}`,
      borderTopColor: T.blue,
      borderRadius: '50%',
      animation: 'cs-spin 0.7s linear infinite',
    }}
  />
);

const Row = ({ children, gap = 8, justify = 'flex-start', wrap = false, align = 'center' }) => (
  <div style={{ display: 'flex', gap, justifyContent: justify, alignItems: align, flexWrap: wrap ? 'wrap' : 'nowrap' }}>
    {children}
  </div>
);

const Col = ({ children, gap = 8 }) => (
  <div style={{ display: 'flex', flexDirection: 'column', gap }}>{children}</div>
);

const Divider = () => <div style={{ height: 1, background: T.border, margin: '12px 0' }} />;

const Markdown = ({ children }) => (
  <div style={S.body}>
    <ReactMarkdown
      remarkPlugins={[remarkGfm]}
      components={{
        a: (p) => <a {...p} target="_blank" rel="noopener noreferrer" style={{ color: T.blue }} />,
        h1: (p) => <h3 style={{ fontSize: 15, margin: '12px 0 6px' }} {...p} />,
        h2: (p) => <h3 style={{ fontSize: 15, margin: '12px 0 6px' }} {...p} />,
        h3: (p) => <h4 style={{ fontSize: 14, margin: '10px 0 6px' }} {...p} />,
        h4: (p) => <h5 style={{ fontSize: 13, margin: '10px 0 4px' }} {...p} />,
        ul: (p) => <ul style={{ paddingLeft: 20, margin: '6px 0' }} {...p} />,
        ol: (p) => <ol style={{ paddingLeft: 20, margin: '6px 0' }} {...p} />,
        li: (p) => <li style={{ marginBottom: 3 }} {...p} />,
        p: (p) => <p style={{ margin: '6px 0' }} {...p} />,
        code: (p) => (
          <code
            style={{
              background: T.sunken,
              padding: '1px 4px',
              borderRadius: 3,
              fontSize: 12,
              fontFamily: T.mono,
            }}
            {...p}
          />
        ),
        pre: (p) => (
          <pre
            style={{
              background: T.sunken,
              padding: 8,
              borderRadius: 4,
              fontSize: 12,
              fontFamily: T.mono,
              overflowX: 'auto',
              whiteSpace: 'pre-wrap',
            }}
            {...p}
          />
        ),
        table: (p) => <table style={{ borderCollapse: 'collapse', width: '100%', fontSize: 12 }} {...p} />,
        th: (p) => <th style={{ border: `1px solid ${T.border}`, padding: 6, textAlign: 'left', background: T.sunken }} {...p} />,
        td: (p) => <td style={{ border: `1px solid ${T.border}`, padding: 6 }} {...p} />,
      }}
    >
      {children || ''}
    </ReactMarkdown>
  </div>
);

// ============================================================================
// RESOLVER HELPER — normalizes { statusCode, body } or plain objects
// ============================================================================
const call = async (name, payload = {}) => {
  const res = await invoke(name, payload);
  const parsed = res && typeof res.body === 'string' ? JSON.parse(res.body) : res;
  if (parsed && parsed.success === false) {
    throw new Error(parsed.error || `${name} failed`);
  }
  return parsed || {};
};

const fmtTime = (iso) => {
  if (!iso) return '';
  try {
    return new Date(iso).toLocaleString();
  } catch {
    return iso;
  }
};

// Helper for staleness severity display
const severity_to_emoji = (severity) => {
  const map = { fresh: '🟢', aging: '🟡', stale: '🟠', critical: '🔴' };
  return map[severity] || '⚪';
};

// ============================================================================
// STREAMING HOOK
// ============================================================================
const useStream = (issueKey, enabled) => {
  const [content, setContent] = useState('');
  const [status, setStatus] = useState('idle'); // idle | streaming | done | error
  const [meta, setMeta] = useState(null);
  const [streamId, setStreamId] = useState(null);
  const [error, setError] = useState(null);

  const cursorRef = useRef(-1);
  const timerRef = useRef(null);
  const aliveRef = useRef(true);

  useEffect(() => {
    aliveRef.current = true;
    return () => {
      aliveRef.current = false;
      if (timerRef.current) clearInterval(timerRef.current);
    };
  }, []);

  const stopPolling = () => {
    if (timerRef.current) {
      clearInterval(timerRef.current);
      timerRef.current = null;
    }
  };

  const poll = useCallback(
    async (id) => {
      try {
        const data = await call('stream-poller', { streamId: id, lastIndex: cursorRef.current });
        if (!aliveRef.current) return;

        if (Array.isArray(data.chunks) && data.chunks.length) {
          const text = data.chunks.map((c) => c.content).join('');
          setContent((prev) => prev + text);
          cursorRef.current = (data.nextIndex ?? cursorRef.current + data.chunks.length) - 1;
        }

        if (data.status === 'done') {
          setStatus('done');
          stopPolling();
        }
      } catch (err) {
        if (!aliveRef.current) return;
        setError(err.message);
        setStatus('error');
        stopPolling();
      }
    },
    []
  );

  const start = useCallback(async () => {
    if (!issueKey) return;
    stopPolling();
    setContent('');
    setMeta(null);
    setError(null);
    setStreamId(null);
    cursorRef.current = -1;
    setStatus('streaming');

    try {
      const data = await call('stream-starter', { issueKey });
      if (!aliveRef.current) return;

      setStreamId(data.streamId);
      setMeta({
        visualEvidence: data.visualEvidence || [],
        retrieval: data.retrievalMetadata || null,
        automation: data.automationResult || null,
        security: data.securityMetadata || null,
      });

      await poll(data.streamId);
      timerRef.current = setInterval(() => poll(data.streamId), 400);
    } catch (err) {
      if (!aliveRef.current) return;
      setError(err.message);
      setStatus('error');
    }
  }, [issueKey, poll]);

  useEffect(() => {
    if (enabled && issueKey) start();
  }, [enabled, issueKey, start]);

  return { content, status, meta, streamId, error, restart: start };
};

// ============================================================================
// NOTIFICATION BELL
// ============================================================================
const NotificationBell = () => {
  const [unread, setUnread] = useState(0);
  const [open, setOpen] = useState(false);
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(false);

  const refreshCount = useCallback(async () => {
    try {
      const d = await call('collab-notifications', { action: 'unreadCount' });
      setUnread(d.unreadCount || 0);
    } catch {
      /* silent */
    }
  }, []);

  useEffect(() => {
    refreshCount();
    const id = setInterval(refreshCount, 30000);
    return () => clearInterval(id);
  }, [refreshCount]);

  const toggle = async () => {
    const next = !open;
    setOpen(next);
    if (!next) return;
    setLoading(true);
    try {
      const d = await call('collab-notifications', { action: 'list', limit: 20 });
      setItems(d.notifications || []);
      setUnread(d.unreadCount || 0);
    } catch {
      setItems([]);
    } finally {
      setLoading(false);
    }
  };

  const markOne = async (id) => {
    try {
      await call('collab-notifications', { action: 'markRead', notificationId: id });
      setItems((prev) => prev.map((n) => (n.id === id ? { ...n, read: true } : n)));
      setUnread((c) => Math.max(0, c - 1));
    } catch {
      /* ignore */
    }
  };

  const markAll = async () => {
    try {
      await call('collab-notifications', { action: 'markAllRead' });
      setItems((prev) => prev.map((n) => ({ ...n, read: true })));
      setUnread(0);
    } catch {
      /* ignore */
    }
  };

  const icons = {
    mention: '💬',
    reply: '↩️',
    annotation: '📝',
    reaction: '👍',
    discussion_created: '🗨️',
    resolved: '✅',
    context_changed: '🔔',  // 🆕 Smart notification icon
  };

  return (
    <div style={{ position: 'relative' }}>
      <button
        onClick={toggle}
        title="Notifications"
        style={{
          background: 'none',
          border: 'none',
          cursor: 'pointer',
          fontSize: 18,
          position: 'relative',
          padding: '2px 6px',
        }}
      >
        🔔
        {unread > 0 && (
          <span
            style={{
              position: 'absolute',
              top: -2,
              right: -2,
              background: '#C9372C',
              color: '#fff',
              borderRadius: 10,
              padding: '0 5px',
              fontSize: 10,
              fontWeight: 700,
              minWidth: 16,
              textAlign: 'center',
            }}
          >
            {unread > 99 ? '99+' : unread}
          </span>
        )}
      </button>

      {open && (
        <div
          style={{
            position: 'absolute',
            top: '100%',
            right: 0,
            width: 320,
            maxHeight: 380,
            overflowY: 'auto',
            background: T.surface,
            border: `1px solid ${T.border}`,
            borderRadius: T.radius,
            boxShadow: '0 8px 20px rgba(9,30,66,0.2)',
            zIndex: 1000,
          }}
        >
          <div style={{ padding: 10, borderBottom: `1px solid ${T.border}` }}>
            <Row justify="space-between">
              <span style={{ fontSize: 13, fontWeight: 700 }}>Notifications</span>
              {unread > 0 && (
                <button style={S.linkBtn} onClick={markAll}>
                  Mark all read
                </button>
              )}
            </Row>
          </div>

          {loading ? (
            <div style={{ padding: 16, textAlign: 'center' }}>
              <Spinner />
            </div>
          ) : items.length === 0 ? (
            <div style={{ padding: 16, ...S.small }}>You're all caught up.</div>
          ) : (
            items.map((n) => (
              <div
                key={n.id}
                onClick={() => !n.read && markOne(n.id)}
                style={{
                  padding: 10,
                  borderBottom: `1px solid ${T.border}`,
                  background: n.read ? 'transparent' : T.blueBg,
                  cursor: n.read ? 'default' : 'pointer',
                }}
              >
                <Col gap={3}>
                  <Row gap={6}>
                    <span>{icons[n.type] || '🔔'}</span>
                    <span style={{ fontSize: 12, fontWeight: 700 }}>{n.title}</span>
                  </Row>
                  <span style={S.small}>{n.message}</span>
                  <span style={{ fontSize: 11, color: T.faint }}>{fmtTime(n.created_at)}</span>
                </Col>
              </div>
            ))
          )}
        </div>
      )}
    </div>
  );
};

// ============================================================================
// ANNOTATIONS
// ============================================================================
const AnnotationList = ({ issueKey, targetId, targetType, streamId, currentUser }) => {
  const [items, setItems] = useState([]);
  const [draft, setDraft] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState(null);

  const load = useCallback(async () => {
    if (!targetId) return;
    try {
      const d = await call('collab-annotations', { action: 'list', issueKey, targetId });
      setItems(d.annotations || []);
    } catch (e) {
      setErr(e.message);
    }
  }, [issueKey, targetId]);

  useEffect(() => {
    load();
  }, [load]);

  const submit = async () => {
    if (!draft.trim()) return;
    setBusy(true);
    setErr(null);
    try {
      await call('collab-annotations', {
        action: 'create',
        issueKey,
        targetType,
        targetId,
        streamId,
        content: draft.trim(),
      });
      setDraft('');
      await load();
    } catch (e) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  };

  const react = async (annotationId, emoji) => {
    try {
      await call('collab-annotations', { action: 'react', annotationId, emoji });
      await load();
    } catch (e) {
      setErr(e.message);
    }
  };

  const remove = async (annotationId) => {
    try {
      await call('collab-annotations', { action: 'delete', annotationId });
      await load();
    } catch (e) {
      setErr(e.message);
    }
  };

  return (
    <div style={S.sunken}>
      <Col gap={8}>
        <span style={S.label}>💬 Team Annotations ({items.length})</span>
        {err && <span style={{ fontSize: 12, color: T.red }}>{err}</span>}

        {items.map((a) => {
          const mine = a.author?.accountId === currentUser?.accountId;
          return (
            <div
              key={a.id}
              style={{
                background: T.surface,
                borderLeft: `3px solid ${T.blue}`,
                borderRadius: 4,
                padding: 8,
              }}
            >
              <Col gap={5}>
                <Row justify="space-between">
                  <Row gap={6}>
                    <span style={{ fontSize: 12, fontWeight: 700 }}>{a.author?.displayName || 'Unknown'}</span>
                    <span style={{ fontSize: 11, color: T.faint }}>{fmtTime(a.created_at)}</span>
                  </Row>
                  {mine && (
                    <button
                      style={{ ...S.linkBtn, color: T.red }}
                      onClick={() => remove(a.id)}
                      title="Delete annotation"
                    >
                      ✕
                    </button>
                  )}
                </Row>

                <span style={S.body}>{a.content}</span>

                <Row gap={5} wrap>
                  {Object.entries(a.reactions || {}).map(([emoji, users]) => {
                    const active = users.includes(currentUser?.accountId);
                    return (
                      <button
                        key={emoji}
                        onClick={() => react(a.id, emoji)}
                        style={{
                          background: active ? T.blueBg : T.sunken,
                          border: `1px solid ${active ? T.blue : T.border}`,
                          borderRadius: 12,
                          padding: '1px 8px',
                          cursor: 'pointer',
                          fontSize: 12,
                        }}
                      >
                        {emoji} {users.length}
                      </button>
                    );
                  })}
                  {['👍', '⚠️', '❓'].map((e) => (
                    <button
                      key={e}
                      onClick={() => react(a.id, e)}
                      style={{
                        background: 'none',
                        border: `1px dashed ${T.border}`,
                        borderRadius: 12,
                        padding: '1px 8px',
                        cursor: 'pointer',
                        fontSize: 12,
                      }}
                    >
                      {e}
                    </button>
                  ))}
                </Row>
              </Col>
            </div>
          );
        })}

        <textarea
          style={S.textarea}
          value={draft}
          maxLength={2000}
          onChange={(e) => setDraft(e.target.value)}
          placeholder="Annotate this output — e.g. 'This ADR is superseded by ADR-012.'"
        />
        <Row justify="space-between">
          <span style={{ fontSize: 11, color: T.faint }}>{draft.length}/2000</span>
          <Button tone="primary" onClick={submit} disabled={busy || !draft.trim()}>
            {busy ? 'Posting…' : 'Post annotation'}
          </Button>
        </Row>
      </Col>
    </div>
  );
};

// ============================================================================
// DISCUSSIONS (threaded)
// ============================================================================
const DiscussionThread = ({ issueKey, streamId, currentUser, pendingTemplate, onTemplateConsumed }) => {
  const [threads, setThreads] = useState([]);
  const [total, setTotal] = useState(0);
  const [draft, setDraft] = useState('');
  const [replyTo, setReplyTo] = useState(null);
  const [replyDraft, setReplyDraft] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState(null);

  // Consume pending template insertion
  useEffect(() => {
    if (pendingTemplate) {
      setDraft((prev) => (prev ? `${prev}\n\n${pendingTemplate}` : pendingTemplate));
      onTemplateConsumed?.();
    }
  }, [pendingTemplate, onTemplateConsumed]);

  const load = useCallback(async () => {
    if (!issueKey) return;
    try {
      const d = await call('collab-discussions', { action: 'list', issueKey });
      setThreads(d.threads || []);
      setTotal(d.total_count || 0);
    } catch (e) {
      setErr(e.message);
    }
  }, [issueKey]);

  useEffect(() => {
    load();
  }, [load]);

  const create = async (content, parentId = null) => {
    setBusy(true);
    setErr(null);
    try {
      await call('collab-discussions', {
        action: 'create',
        issueKey,
        streamId,
        content,
        parentId,
      });
      await load();
      return true;
    } catch (e) {
      setErr(e.message);
      return false;
    } finally {
      setBusy(false);
    }
  };

  const submitRoot = async () => {
    if (!draft.trim()) return;
    if (await create(draft.trim())) setDraft('');
  };

  const submitReply = async (parentId) => {
    if (!replyDraft.trim()) return;
    if (await create(replyDraft.trim(), parentId)) {
      setReplyDraft('');
      setReplyTo(null);
    }
  };

  const toggleResolve = async (node) => {
    try {
      await call('collab-discussions', {
        action: node.resolved ? 'unresolve' : 'resolve',
        discussionId: node.id,
      });
      await load();
    } catch (e) {
      setErr(e.message);
    }
  };

  const ReplyBox = ({ parentId }) => (
    <div style={{ marginTop: 6 }}>
      <Col gap={6}>
        <textarea
          style={{ ...S.textarea, minHeight: 52 }}
          value={replyDraft}
          maxLength={5000}
          autoFocus
          onChange={(e) => setReplyDraft(e.target.value)}
          placeholder="Reply… use @accountId to mention a teammate"
        />
        <Row gap={6}>
          <Button tone="primary" onClick={() => submitReply(parentId)} disabled={busy}>
            Reply
          </Button>
          <Button
            tone="subtle"
            onClick={() => {
              setReplyTo(null);
              setReplyDraft('');
            }}
          >
            Cancel
          </Button>
        </Row>
      </Col>
    </div>
  );

  const Node = ({ node, depth }) => (
    <div
      style={{
        marginLeft: depth ? 14 : 0,
        paddingLeft: depth ? 10 : 0,
        borderLeft: depth ? `2px solid ${T.border}` : 'none',
        marginTop: 6,
      }}
    >
      <Col gap={5}>
        <Row gap={6} wrap>
          <span style={{ fontSize: 12, fontWeight: 700 }}>{node.author?.displayName || 'Unknown'}</span>
          <span style={{ fontSize: 11, color: T.faint }}>{fmtTime(node.created_at)}</span>
          {node.resolved && <Badge tone="success">✓ Resolved</Badge>}
          {node.reply_count > 0 && depth === 0 && <Badge>{node.reply_count} replies</Badge>}
        </Row>

        <span style={{ ...S.body, opacity: node.resolved ? 0.75 : 1 }}>{node.content}</span>

        {node.resolution && (
          <div style={{ background: T.greenBg, borderRadius: 4, padding: 6 }}>
            <span style={{ fontSize: 12, color: T.green }}>
              <strong>Resolution:</strong> {node.resolution}
            </span>
          </div>
        )}

        <Row gap={12}>
          <button style={S.linkBtn} onClick={() => setReplyTo(node.id)}>
            ↩️ Reply
          </button>
          {depth === 0 && (
            <button
              style={{ ...S.linkBtn, color: node.resolved ? T.faint : T.green }}
              onClick={() => toggleResolve(node)}
            >
              {node.resolved ? '↺ Reopen' : '✓ Resolve thread'}
            </button>
          )}
        </Row>

        {replyTo === node.id && <ReplyBox parentId={node.id} />}

        {(node.replies || []).map((r) => (
          <Node key={r.id} node={r} depth={depth + 1} />
        ))}
      </Col>
    </div>
  );

  return (
    <div style={S.sunken}>
      <Col gap={10}>
        <span style={S.label}>🗨️ Context Discussions ({total})</span>

        {err && <span style={{ fontSize: 12, color: T.red }}>{err}</span>}

        {threads.length === 0 && <span style={S.small}>No discussions yet — start one below.</span>}

        {threads.map((t) => (
          <div
            key={t.id}
            style={{
              background: T.surface,
              borderLeft: `3px solid ${t.resolved ? T.green : T.blue}`,
              borderRadius: 4,
              padding: 10,
            }}
          >
            <Node node={t} depth={0} />
          </div>
        ))}

        <Divider />

        <span style={S.label}>Start a discussion</span>
        <textarea
          style={S.textarea}
          value={draft}
          maxLength={5000}
          onChange={(e) => setDraft(e.target.value)}
          placeholder="Ask about a constraint, challenge a decision, or pull in a teammate with @accountId…"
        />
        <Row justify="space-between">
          <span style={{ fontSize: 11, color: T.faint }}>{draft.length}/5000</span>
          <Button tone="primary" onClick={submitRoot} disabled={busy || !draft.trim()}>
            {busy ? 'Posting…' : 'Start discussion'}
          </Button>
        </Row>
      </Col>
    </div>
  );
};

// ============================================================================
// STALENESS REPORT VIEWER
// ============================================================================
const StalenessReport = () => {
  const [report, setReport] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [open, setOpen] = useState(false);

  const load = useCallback(async (forceRefresh = false) => {
    setLoading(true);
    setError(null);
    try {
      const d = await call('smart-notif-staleness-report', { forceRefresh });
      setReport(d);
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (open) load();
  }, [open, load]);

  const severityColors = {
    fresh: T.green,
    aging: '#FFAB00',
    stale: '#FF8B00',
    critical: T.red,
  };

  return (
    <div style={S.sunken}>
      <Col gap={10}>
        <Row justify="space-between" align="center">
          <Row gap={8} align="center">
            <span style={S.label}>🕰️ Knowledge Hygiene</span>
            <button style={S.linkBtn} onClick={() => setOpen((v) => !v)}>
              {open ? '▾ Hide' : '▸ Show'}
            </button>
          </Row>
          {open && (
            <Button
              tone="subtle"
              onClick={() => load(true)}
              disabled={loading}
            >
              {loading ? 'Refreshing…' : '🔄 Refresh'}
            </Button>
          )}
        </Row>

        {open && (
          <Col gap={10}>
            {error && (
              <div style={{ background: T.redBg, borderRadius: 4, padding: 8 }}>
                <span style={{ fontSize: 12, color: T.red }}>{error}</span>
              </div>
            )}

            {loading && !report && (
              <Row gap={8} justify="center">
                <Spinner />
                <span style={S.small}>Scanning content…</span>
              </Row>
            )}

            {report && (
              <>
                {/* Summary */}
                <Row gap={8} wrap>
                  {[
                    { label: 'Total', count: report.summary.total_nodes, color: T.text },
                    { label: 'Fresh', count: report.summary.fresh, color: T.green },
                    { label: 'Aging', count: report.summary.aging, color: '#FFAB00' },
                    { label: 'Stale', count: report.summary.stale, color: '#FF8B00' },
                    { label: 'Critical', count: report.summary.critical, color: T.red },
                  ].map((s) => (
                    <div
                      key={s.label}
                      style={{
                        background: T.surface,
                        border: `1px solid ${T.border}`,
                        borderRadius: 4,
                        padding: '6px 10px',
                        minWidth: 80,
                      }}
                    >
                      <div style={{ fontSize: 11, color: T.faint }}>{s.label}</div>
                      <div style={{ fontSize: 16, fontWeight: 700, color: s.color }}>
                        {s.count}
                      </div>
                    </div>
                  ))}
                </Row>

                <span style={{ fontSize: 11, color: T.faint }}>
                  Last updated: {fmtTime(report.generated_at)}
                </span>

                {/* Top recommendations */}
                {report.top_recommendations?.length > 0 && (
                  <Col gap={6}>
                    <span style={{ fontSize: 12, fontWeight: 700 }}>
                      🎯 Top Recommendations
                    </span>
                    {report.top_recommendations.map((rec, idx) => (
                      <div
                        key={idx}
                        style={{
                          background: T.surface,
                          borderLeft: `4px solid ${severityColors[rec.severity]}`,
                          borderRadius: 4,
                          padding: 8,
                        }}
                      >
                        <Col gap={4}>
                          <Row gap={6} align="center">
                            <Badge tone={rec.severity === 'critical' ? 'danger' : 'warning'}>
                              {rec.severity.toUpperCase()}
                            </Badge>
                            <span style={{ fontSize: 13, fontWeight: 600 }}>
                              {rec.title}
                            </span>
                          </Row>
                          <span style={S.small}>{rec.recommendation}</span>
                          {rec.url && (
                            <a
                              href={rec.url}
                              target="_blank"
                              rel="noopener noreferrer"
                              style={{ ...S.linkBtn, fontSize: 11 }}
                            >
                              View source →
                            </a>
                          )}
                        </Col>
                      </div>
                    ))}
                  </Col>
                )}

                {/* Full list */}
                {report.items?.length > 0 && (
                  <Col gap={6}>
                    <span style={{ fontSize: 12, fontWeight: 700 }}>
                      📋 All Stale Items ({report.items.length})
                    </span>
                    <div style={{ maxHeight: 400, overflowY: 'auto' }}>
                      {report.items.slice(0, 20).map((item, idx) => (
                        <div
                          key={idx}
                          style={{
                            background: T.surface,
                            borderLeft: `3px solid ${severityColors[item.severity]}`,
                            borderRadius: 4,
                            padding: 8,
                            marginBottom: 6,
                          }}
                        >
                          <Row justify="space-between" align="flex-start">
                            <Col gap={3} style={{ flex: 1 }}>
                              <Row gap={6} wrap>
                                <Badge tone={item.severity === 'critical' ? 'danger' :
                                             item.severity === 'stale' ? 'warning' : 'neutral'}>
                                  {severity_to_emoji(item.severity)} {item.severity}
                                </Badge>
                                <span style={{ fontSize: 12, fontWeight: 600 }}>
                                  {item.title}
                                </span>
                              </Row>
                              <Row gap={12} wrap>
                                <span style={{ fontSize: 11, color: T.faint }}>
                                  📅 {item.days_since_update} days old
                                </span>
                                <span style={{ fontSize: 11, color: T.faint }}>
                                  📌 {item.reference_count} refs
                                </span>
                                <span style={{ fontSize: 11, color: T.faint }}>
                                  👥 {item.user_count} users
                                </span>
                                <span style={{ fontSize: 11, color: T.faint }}>
                                  🎯 Score: {item.staleness_score}
                                </span>
                              </Row>
                              <span style={{ fontSize: 11, color: T.subtle }}>
                                {item.recommendation}
                              </span>
                            </Col>
                          </Row>
                        </div>
                      ))}
                      {report.items.length > 20 && (
                        <span style={{ fontSize: 11, color: T.faint, textAlign: 'center', padding: 8 }}>
                          …and {report.items.length - 20} more items
                        </span>
                      )}
                    </div>
                  </Col>
                )}

                {report.items?.length === 0 && (
                  <div style={{ background: T.greenBg, borderRadius: 4, padding: 12, textAlign: 'center' }}>
                    <span style={{ fontSize: 13, color: T.green, fontWeight: 600 }}>
                      ✅ No stale content detected! Your knowledge base is healthy.
                    </span>
                  </div>
                )}
              </>
            )}
          </Col>
        )}
      </Col>
    </div>
  );
};

// Helper (add this near other helpers at the top of the file)
const severity_to_emoji = (severity) => {
  const map = { fresh: '🟢', aging: '🟡', stale: '🟠', critical: '🔴' };
  return map[severity] || '⚪';
};

// ============================================================================
// TEMPLATES LIBRARY (Phase 2)
// ============================================================================
const TEMPLATES_CATEGORIES = [
  { value: 'security', label: '🔒 Security' },
  { value: 'architecture', label: '🏗️ Architecture' },
  { value: 'performance', label: '⚡ Performance' },
  { value: 'process', label: '📋 Process' },
  { value: 'incident', label: '🚨 Incident' },
  { value: 'onboarding', label: '👋 Onboarding' },
  { value: 'review', label: '🔍 Review' },
  { value: 'custom', label: '🎨 Custom' },
];

const CATEGORY_COLORS = {
  security: T.red,
  architecture: T.blue,
  performance: '#FFAB00',
  process: T.green,
  incident: '#FF8B00',
  onboarding: T.purple,
  review: '#00B8D9',
  custom: T.faint,
};

const TemplatesLibrary = ({ currentUser, onApplyTemplate }) => {
  const [open, setOpen] = useState(false);
  const [templates, setTemplates] = useState([]);
  const [categories, setCategories] = useState([]);
  const [popularTags, setPopularTags] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  // Filters
  const [selectedCategory, setSelectedCategory] = useState(null);
  const [selectedTag, setSelectedTag] = useState(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [sortBy, setSortBy] = useState('rating');

  // Modals
  const [editing, setEditing] = useState(null); // null | 'new' | template object
  const [viewing, setViewing] = useState(null);
  const [applying, setApplying] = useState(null);

  const loadTemplates = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await call('collab-templates', {
        action: 'list',
        category: selectedCategory,
        tag: selectedTag,
        search: searchQuery,
        sortBy,
        limit: 50,
      });
      setTemplates(res.templates || []);
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }, [selectedCategory, selectedTag, searchQuery, sortBy]);

  const loadMetadata = useCallback(async () => {
    try {
      const [catRes, tagRes] = await Promise.all([
        call('collab-templates', { action: 'categories' }),
        call('collab-templates', { action: 'popularTags', limit: 15 }),
      ]);
      setCategories(catRes.categories || []);
      setPopularTags(tagRes.tags || []);
    } catch (e) {
      console.error('Failed to load template metadata:', e);
    }
  }, []);

  useEffect(() => {
    if (open) {
      loadTemplates();
      loadMetadata();
    }
  }, [open, loadTemplates, loadMetadata]);

  const handleRate = async (templateId, rating) => {
    try {
      await call('collab-templates', { action: 'rate', templateId, rating });
      await loadTemplates();
    } catch (e) {
      setError(e.message);
    }
  };

  return (
    <div style={S.sunken}>
      <Col gap={10}>
        <Row justify="space-between" align="center">
          <Row gap={8} align="center">
            <span style={S.label}>📚 Templates Library</span>
            <button
              style={S.linkBtn}
              onClick={() => setOpen((v) => !v)}
            >
              {open ? '▾ Hide' : '▸ Show'}
            </button>
          </Row>
          {open && (
            <Button tone="primary" onClick={() => setEditing('new')}>
              + Create
            </Button>
          )}
        </Row>

        {open && (
          <Col gap={10}>
            {/* FILTERS */}
            <div style={{ ...S.card, padding: 10 }}>
              <Col gap={8}>
                <input
                  type="text"
                  placeholder="Search templates by name, description, tag, or content…"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  style={S.input}
                />

                <Row gap={6} wrap>
                  <span style={{ fontSize: 11, color: T.faint, alignSelf: 'center' }}>Sort:</span>
                  {[
                    { v: 'rating', l: '⭐ Rating' },
                    { v: 'usage', l: '🔥 Usage' },
                    { v: 'recent', l: '🕐 Recent' },
                    { v: 'name', l: '🔤 Name' },
                  ].map((s) => (
                    <button
                      key={s.v}
                      onClick={() => setSortBy(s.v)}
                      style={{
                        background: sortBy === s.v ? T.blue : 'transparent',
                        color: sortBy === s.v ? '#fff' : T.text,
                        border: `1px solid ${T.border}`,
                        borderRadius: 4,
                        padding: '3px 10px',
                        cursor: 'pointer',
                        fontSize: 11,
                        fontWeight: 600,
                      }}
                    >
                      {s.l}
                    </button>
                  ))}
                </Row>

                <Row gap={5} wrap>
                  <button
                    onClick={() => setSelectedCategory(null)}
                    style={{
                      background: !selectedCategory ? T.blue : 'transparent',
                      color: !selectedCategory ? '#fff' : T.text,
                      border: `1px solid ${T.border}`,
                      borderRadius: 4,
                      padding: '2px 8px',
                      cursor: 'pointer',
                      fontSize: 11,
                    }}
                  >
                    All
                  </button>
                  {categories.map((c) => (
                    <button
                      key={c.name}
                      onClick={() => setSelectedCategory(selectedCategory === c.name ? null : c.name)}
                      style={{
                        background: selectedCategory === c.name ? T.blue : 'transparent',
                        color: selectedCategory === c.name ? '#fff' : T.text,
                        border: `1px solid ${T.border}`,
                        borderRadius: 4,
                        padding: '2px 8px',
                        cursor: 'pointer',
                        fontSize: 11,
                      }}
                    >
                      {c.name} ({c.count})
                    </button>
                  ))}
                </Row>

                {popularTags.length > 0 && (
                  <Row gap={5} wrap>
                    {popularTags.map((t) => (
                      <button
                        key={t.tag}
                        onClick={() => setSelectedTag(selectedTag === t.tag ? null : t.tag)}
                        style={{
                          background: selectedTag === t.tag ? T.purple : T.sunken,
                          color: selectedTag === t.tag ? '#fff' : T.text,
                          border: 'none',
                          borderRadius: 12,
                          padding: '2px 8px',
                          cursor: 'pointer',
                          fontSize: 11,
                        }}
                      >
                        #{t.tag} ({t.count})
                      </button>
                    ))}
                  </Row>
                )}
              </Col>
            </div>

            {error && (
              <div style={{ background: T.redBg, borderRadius: 4, padding: 8 }}>
                <span style={{ fontSize: 12, color: T.red }}>{error}</span>
              </div>
            )}

            {loading ? (
              <Row gap={8} justify="center">
                <Spinner />
                <span style={S.small}>Loading templates…</span>
              </Row>
            ) : templates.length === 0 ? (
              <div style={{ ...S.card, textAlign: 'center', padding: 20 }}>
                <Col gap={4} align="center">
                  <span style={{ fontSize: 24 }}>📝</span>
                  <span style={{ fontWeight: 700 }}>No templates found</span>
                  <span style={S.small}>Create the first template to help your team!</span>
                </Col>
              </div>
            ) : (
              templates.map((t) => (
                <TemplateCard
                  key={t.id}
                  template={t}
                  currentUser={currentUser}
                  onApply={() => setApplying(t)}
                  onView={() => setViewing(t)}
                  onEdit={() => setEditing(t)}
                  onRate={(r) => handleRate(t.id, r)}
                />
              ))
            )}
          </Col>
        )}

        {/* MODALS */}
        {editing && (
          <TemplateEditor
            template={editing === 'new' ? null : editing}
            currentUser={currentUser}
            onClose={() => setEditing(null)}
            onSaved={() => {
              setEditing(null);
              loadTemplates();
            }}
          />
        )}

        {viewing && (
          <TemplateViewModal
            template={viewing}
            currentUser={currentUser}
            onClose={() => setViewing(null)}
            onEdit={() => {
              setEditing(viewing);
              setViewing(null);
            }}
            onApply={() => {
              setApplying(viewing);
              setViewing(null);
            }}
          />
        )}

        {applying && (
          <TemplateApplyModal
            template={applying}
            onClose={() => setApplying(null)}
            onApply={(rendered) => {
              onApplyTemplate(rendered);
              setApplying(null);
            }}
          />
        )}
      </Col>
    </div>
  );
};

const TemplateCard = ({ template, currentUser, onApply, onView, onEdit, onRate }) => {
  const color = CATEGORY_COLORS[template.category] || T.faint;
  const isAuthor = template.author?.accountId === currentUser?.accountId;

  return (
    <div
      style={{
        background: T.surface,
        borderLeft: `4px solid ${color}`,
        borderRadius: 4,
        padding: 10,
      }}
    >
      <Col gap={6}>
        <Row justify="space-between" align="flex-start">
          <Col gap={4}>
            <button
              onClick={onView}
              style={{
                background: 'none',
                border: 'none',
                padding: 0,
                fontSize: 14,
                fontWeight: 700,
                color: T.text,
                cursor: 'pointer',
                textAlign: 'left',
              }}
            >
              {template.name}
            </button>
            <Row gap={5} wrap>
              <Badge>{template.category}</Badge>
              <Badge tone="neutral">v{template.version}</Badge>
              {isAuthor && <Badge tone="success">yours</Badge>}
            </Row>
          </Col>

          <Col gap={2} align="flex-end">
            <span style={{ fontSize: 11, color: T.faint }}>
              ⭐ {template.rating.toFixed(1)} ({template.rating_count})
            </span>
            <span style={{ fontSize: 11, color: T.faint }}>🔥 {template.usage_count} uses</span>
          </Col>
        </Row>

        {template.description && <span style={S.small}>{template.description}</span>}

        {template.tags?.length > 0 && (
          <Row gap={4} wrap>
            {template.tags.map((tag) => (
              <span
                key={tag}
                style={{
                  background: T.sunken,
                  borderRadius: 10,
                  padding: '1px 8px',
                  fontSize: 11,
                  color: T.text,
                }}
              >
                #{tag}
              </span>
            ))}
          </Row>
        )}

        <div
          style={{
            background: T.sunken,
            borderRadius: 4,
            padding: 6,
            maxHeight: 70,
            overflow: 'hidden',
            position: 'relative',
          }}
        >
          <pre
            style={{
              margin: 0,
              fontSize: 11,
              fontFamily: T.mono,
              whiteSpace: 'pre-wrap',
              color: T.subtle,
            }}
          >
            {template.content.substring(0, 220)}
            {template.content.length > 220 && '…'}
          </pre>
        </div>

        {template.variables?.length > 0 && (
          <span style={{ fontSize: 11, color: T.faint }}>
            Variables: {template.variables.map((v) => `{{${v}}}`).join(', ')}
          </span>
        )}

        <Row justify="space-between" align="center">
          <span style={{ fontSize: 11, color: T.faint }}>
            by {template.author?.displayName} • {new Date(template.updated_at).toLocaleDateString()}
          </span>
          <Row gap={4}>
            {[1, 2, 3, 4, 5].map((star) => (
              <button
                key={star}
                onClick={() => onRate(star)}
                title={`Rate ${star} star${star > 1 ? 's' : ''}`}
                style={{
                  background: 'none',
                  border: 'none',
                  cursor: 'pointer',
                  fontSize: 14,
                  padding: '0 1px',
                  color: star <= Math.round(template.rating) ? '#FFAB00' : T.border,
                }}
              >
                ★
              </button>
            ))}
            <Button tone="primary" onClick={onApply} style={{ padding: '4px 10px', fontSize: 12 }}>
              Apply
            </Button>
            {isAuthor && (
              <Button tone="subtle" onClick={onEdit} style={{ padding: '4px 10px', fontSize: 12 }}>
                Edit
              </Button>
            )}
          </Row>
        </Row>
      </Col>
    </div>
  );
};

const TemplateEditor = ({ template, currentUser, onClose, onSaved }) => {
  const isEdit = !!template;
  const [name, setName] = useState(template?.name || '');
  const [description, setDescription] = useState(template?.description || '');
  const [content, setContent] = useState(template?.content || '');
  const [category, setCategory] = useState(template?.category || 'custom');
  const [tags, setTags] = useState(template?.tags?.join(', ') || '');
  const [changeNote, setChangeNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  const variables = [...new Set((content.match(/\{\{([a-zA-Z0-9_]+)\}\}/g) || []).map((v) => v.replace(/[{}]/g, '')))];

  const submit = async () => {
    if (!name.trim() || !content.trim()) {
      setError('Name and content are required');
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const tagList = tags
        .split(',')
        .map((t) => t.trim())
        .filter(Boolean);

      if (isEdit) {
        await call('collab-templates', {
          action: 'update',
          templateId: template.id,
          name: name.trim(),
          description: description.trim(),
          content,
          category,
          tags: tagList,
          changeNote: changeNote.trim() || undefined,
        });
      } else {
        await call('collab-templates', {
          action: 'create',
          name: name.trim(),
          description: description.trim(),
          content,
          category,
          tags: tagList,
          visibility: 'team',
        });
      }
      onSaved();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div style={S.overlay}>
      <div style={S.modal}>
        <Col gap={12}>
          <Row justify="space-between">
            <h2 style={{ margin: 0, fontSize: 18 }}>{isEdit ? '✏️ Edit Template' : '📝 Create Template'}</h2>
            <button style={S.linkBtn} onClick={onClose}>
              ✕ Close
            </button>
          </Row>

          {error && (
            <div style={{ background: T.redBg, borderRadius: 4, padding: 8 }}>
              <span style={{ fontSize: 12, color: T.red }}>{error}</span>
            </div>
          )}

          <Col gap={4}>
            <span style={{ fontSize: 12, fontWeight: 700 }}>Template Name *</span>
            <input
              type="text"
              value={name}
              maxLength={100}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g., Security Review Checklist"
              style={S.input}
            />
          </Col>

          <Col gap={4}>
            <span style={{ fontSize: 12, fontWeight: 700 }}>Description</span>
            <input
              type="text"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Brief description of when to use this template"
              style={S.input}
            />
          </Col>

          <Col gap={4}>
            <span style={{ fontSize: 12, fontWeight: 700 }}>Category *</span>
            <select
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              style={S.input}
            >
              {TEMPLATES_CATEGORIES.map((c) => (
                <option key={c.value} value={c.value}>
                  {c.label}
                </option>
              ))}
            </select>
          </Col>

          <Col gap={4}>
            <span style={{ fontSize: 12, fontWeight: 700 }}>Tags (comma-separated)</span>
            <input
              type="text"
              value={tags}
              onChange={(e) => setTags(e.target.value)}
              placeholder="e.g., compliance, q3, backend"
              style={S.input}
            />
          </Col>

          <Col gap={4}>
            <span style={{ fontSize: 12, fontWeight: 700 }}>
              Content * (Markdown + {'{{variables}}'} supported)
            </span>
            <textarea
              value={content}
              maxLength={10000}
              onChange={(e) => setContent(e.target.value)}
              placeholder={
                '# Template Title\n\nUse {{variable_name}} for placeholders.\n\nExample:\n# Security Review for {{project_name}}\n\n- [ ] Encryption at rest enabled\n- [ ] Deadline: {{deadline}}'
              }
              style={{ ...S.textarea, minHeight: 200, fontFamily: T.mono }}
            />
            <span style={{ fontSize: 11, color: T.faint }}>{content.length}/10000</span>
          </Col>

          {variables.length > 0 && (
            <div style={{ background: T.blueBg, borderRadius: 4, padding: 8 }}>
              <span style={{ fontSize: 12, fontWeight: 700 }}>🔧 Detected Variables:</span>
              <Row gap={4} wrap style={{ marginTop: 4 }}>
                {variables.map((v) => (
                  <Badge key={v} tone="info">
                    {`{{${v}}}`}
                  </Badge>
                ))}
              </Row>
              <span style={{ fontSize: 11, color: T.faint, display: 'block', marginTop: 4 }}>
                Users will fill these in when applying the template.
              </span>
            </div>
          )}

          {isEdit && (
            <Col gap={4}>
              <span style={{ fontSize: 12, fontWeight: 700 }}>Change Note (optional)</span>
              <input
                type="text"
                value={changeNote}
                onChange={(e) => setChangeNote(e.target.value)}
                placeholder="e.g., Added encryption checklist item"
                style={S.input}
              />
            </Col>
          )}

          <Row justify="flex-end" gap={8}>
            <Button tone="subtle" onClick={onClose}>
              Cancel
            </Button>
            <Button tone="primary" onClick={submit} disabled={busy || !name.trim() || !content.trim()}>
              {busy ? 'Saving…' : isEdit ? 'Update Template' : 'Create Template'}
            </Button>
          </Row>
        </Col>
      </div>
    </div>
  );
};

const TemplateViewModal = ({ template, currentUser, onClose, onEdit, onApply }) => {
  const [selectedVersion, setSelectedVersion] = useState(template.version);
  const [versionContent, setVersionContent] = useState(template.content);
  const [rolling, setRolling] = useState(false);
  const isAuthor = template.author?.accountId === currentUser?.accountId;

  const loadVersion = async (versionNum) => {
    setSelectedVersion(versionNum);
    try {
      const res = await call('collab-templates', {
        action: 'version',
        templateId: template.id,
        versionNumber: versionNum,
      });
      if (res.version) setVersionContent(res.version.content);
    } catch (e) {
      console.error('Failed to load version:', e);
    }
  };

  const handleRollback = async () => {
    setRolling(true);
    try {
      await call('collab-templates', {
        action: 'rollback',
        templateId: template.id,
        targetVersion: selectedVersion,
      });
      onClose();
      window.location.reload();
    } catch (e) {
      alert('Failed to rollback: ' + e.message);
    } finally {
      setRolling(false);
    }
  };

  return (
    <div style={S.overlay}>
      <div style={S.modal}>
        <Col gap={12}>
          <Row justify="space-between" align="flex-start">
            <Col gap={4}>
              <h2 style={{ margin: 0, fontSize: 18 }}>{template.name}</h2>
              <Row gap={5} wrap>
                <Badge>{template.category}</Badge>
                <Badge tone="neutral">v{template.version}</Badge>
                <span style={{ fontSize: 11, color: T.faint }}>
                  by {template.author?.displayName} • {fmtTime(template.updated_at)}
                </span>
              </Row>
            </Col>
            <button style={S.linkBtn} onClick={onClose}>
              ✕
            </button>
          </Row>

          {template.description && <span style={S.small}>{template.description}</span>}

          <Row gap={16}>
            <span style={S.small}>
              ⭐ <strong>{template.rating.toFixed(1)}</strong> ({template.rating_count} ratings)
            </span>
            <span style={S.small}>
              🔥 <strong>{template.usage_count}</strong> uses
            </span>
          </Row>

          {template.tags?.length > 0 && (
            <Row gap={4} wrap>
              {template.tags.map((tag) => (
                <Badge key={tag} tone="neutral">
                  #{tag}
                </Badge>
              ))}
            </Row>
          )}

          {template.version_history?.length > 1 && (
            <div style={{ ...S.card, padding: 10 }}>
              <Col gap={6}>
                <span style={{ fontSize: 12, fontWeight: 700 }}>📜 Version History</span>
                {[...template.version_history]
                  .reverse()
                  .map((v) => (
                    <div
                      key={v.version}
                      onClick={() => loadVersion(v.version)}
                      style={{
                        display: 'flex',
                        justifyContent: 'space-between',
                        padding: 4,
                        background: selectedVersion === v.version ? T.blueBg : 'transparent',
                        borderRadius: 4,
                        cursor: 'pointer',
                        fontSize: 12,
                      }}
                    >
                      <span>
                        v{v.version}: {v.change_note}
                      </span>
                      <span style={{ color: T.faint }}>{new Date(v.changed_at).toLocaleDateString()}</span>
                    </div>
                  ))}
                {isAuthor && selectedVersion < template.version && (
                  <Button tone="warning" onClick={handleRollback} disabled={rolling} style={{ marginTop: 6 }}>
                    {rolling ? 'Rolling back…' : `⏪ Rollback to v${selectedVersion}`}
                  </Button>
                )}
              </Col>
            </div>
          )}

          <div style={{ ...S.sunken, maxHeight: 400, overflowY: 'auto' }}>
            <pre style={{ margin: 0, fontSize: 12, fontFamily: T.mono, whiteSpace: 'pre-wrap' }}>
              {versionContent}
            </pre>
          </div>

          {template.variables?.length > 0 && (
            <div style={{ background: T.blueBg, borderRadius: 4, padding: 8 }}>
              <span style={{ fontSize: 12, fontWeight: 700 }}>🔧 Variables:</span>
              <Row gap={4} wrap style={{ marginTop: 4 }}>
                {template.variables.map((v) => (
                  <Badge key={v} tone="info">
                    {`{{${v}}}`}
                  </Badge>
                ))}
              </Row>
            </div>
          )}

          <Row justify="flex-end" gap={8}>
            {isAuthor && (
              <Button tone="subtle" onClick={onEdit}>
                ✏️ Edit
              </Button>
            )}
            <Button tone="primary" onClick={onApply}>
              Apply Template
            </Button>
          </Row>
        </Col>
      </div>
    </div>
  );
};

const TemplateApplyModal = ({ template, onClose, onApply }) => {
  const [variables, setVariables] = useState(() => {
    const initial = {};
    (template.variables || []).forEach((v) => {
      initial[v] = '';
    });
    return initial;
  });
  const [rendered, setRendered] = useState(template.content);

  useEffect(() => {
    let result = template.content;
    Object.entries(variables).forEach(([key, value]) => {
      result = result.replace(new RegExp(`\\{\\{${key}\\}\\}`, 'g'), value || `{{${key}}}`);
    });
    setRendered(result);
  }, [variables, template.content]);

  const handleApply = async () => {
    try {
      await call('collab-templates', { action: 'use', templateId: template.id });
    } catch (e) {
      console.error('Failed to record usage:', e);
    }
    onApply(rendered);
  };

  return (
    <div style={S.overlay}>
      <div style={S.modal}>
        <Col gap={12}>
          <Row justify="space-between">
            <h2 style={{ margin: 0, fontSize: 18 }}>Apply: {template.name}</h2>
            <button style={S.linkBtn} onClick={onClose}>
              ✕
            </button>
          </Row>

          {template.variables?.length > 0 && (
            <div style={{ background: T.blueBg, borderRadius: 6, padding: 10 }}>
              <Col gap={8}>
                <span style={{ fontSize: 12, fontWeight: 700 }}>🔧 Fill in Variables</span>
                {template.variables.map((v) => (
                  <Col key={v} gap={2}>
                    <span style={{ fontSize: 11, fontWeight: 700, fontFamily: T.mono }}>{`{{${v}}}`}</span>
                    <input
                      type="text"
                      value={variables[v] || ''}
                      onChange={(e) => setVariables({ ...variables, [v]: e.target.value })}
                      placeholder={`Enter value for ${v}`}
                      style={S.input}
                    />
                  </Col>
                ))}
              </Col>
            </div>
          )}

          <Col gap={4}>
            <span style={{ fontSize: 12, fontWeight: 700 }}>Preview</span>
            <div style={{ ...S.sunken, maxHeight: 400, overflowY: 'auto' }}>
              <pre style={{ margin: 0, fontSize: 12, fontFamily: T.mono, whiteSpace: 'pre-wrap' }}>
                {rendered}
              </pre>
            </div>
          </Col>

          <Row justify="flex-end" gap={8}>
            <Button tone="subtle" onClick={onClose}>
              Cancel
            </Button>
            <Button tone="primary" onClick={handleApply}>
              Apply to Discussion
            </Button>
          </Row>
        </Col>
      </div>
    </div>
  );
};

// ============================================================================
// AUTOMATION BADGE
// ============================================================================
const ACTION_META = {
  create_jira_ticket: { icon: '🎫', label: 'Created Jira ticket', tone: 'success' },
  flag_pull_request: { icon: '🚩', label: 'Flagged pull request', tone: 'warning' },
  send_slack_alert: { icon: '📢', label: 'Sent Slack alert', tone: 'danger' },
  no_action: { icon: '✅', label: 'No action needed', tone: 'neutral' },
};

const AutomationBadge = ({ automation }) => {
  const [showPayload, setShowPayload] = useState(false);
  if (!automation) return null;

  const meta = ACTION_META[automation.actionType] || ACTION_META.no_action;
  const executed = automation.execution?.status === 'success';
  const skipped = automation.execution?.status === 'skipped_low_confidence';
  const bg = { success: T.greenBg, warning: T.yellowBg, danger: T.redBg, neutral: T.sunken }[meta.tone];

  return (
    <div style={{ background: bg, borderRadius: T.radius, padding: 12 }}>
      <Col gap={8}>
        <Row gap={8} wrap>
          <span style={{ fontSize: 14 }}>
            {meta.icon} <strong>🤖 {meta.label}</strong>
          </span>
          <Badge tone={executed ? 'success' : skipped ? 'warning' : 'info'}>
            {executed ? '✓ Executed' : skipped ? '⏸ Skipped' : 'Decided'}
          </Badge>
          <Badge>Confidence {Math.round((automation.confidence || 0) * 100)}%</Badge>
          <Badge>Threshold {Math.round((automation.threshold || 0) * 100)}%</Badge>
        </Row>

        {automation.reasoning && (
          <span style={S.small}>
            <strong>Reasoning:</strong> {automation.reasoning}
          </span>
        )}

        {skipped && automation.execution?.reason && (
          <span style={{ fontSize: 11, color: T.faint, fontStyle: 'italic' }}>
            {automation.execution.reason}
          </span>
        )}

        {executed && automation.actionPayload && (
          <>
            <button style={S.linkBtn} onClick={() => setShowPayload((v) => !v)}>
              {showPayload ? '▾ Hide' : '▸ Show'} action payload
            </button>
            {showPayload && (
              <pre
                style={{
                  margin: 0,
                  background: T.surface,
                  border: `1px solid ${T.border}`,
                  borderRadius: 4,
                  padding: 8,
                  fontSize: 11,
                  overflowX: 'auto',
                  whiteSpace: 'pre-wrap',
                }}
              >
                {JSON.stringify(automation.actionPayload, null, 2)}
              </pre>
            )}
          </>
        )}
      </Col>
    </div>
  );
};

// ============================================================================
// RETRIEVAL TRANSPARENCY
// ============================================================================
const RetrievalPanel = ({ retrieval }) => {
  const [open, setOpen] = useState(false);
  if (!retrieval?.topNodes?.length) return null;

  return (
    <div style={S.card}>
      <Col gap={8}>
        <Row justify="space-between">
          <span style={S.label}>🔍 How this context was found</span>
          <button style={S.linkBtn} onClick={() => setOpen((v) => !v)}>
            {open ? 'Hide' : 'Show'}
          </button>
        </Row>

        {open &&
          retrieval.topNodes.map((n) => (
            <div key={n.id} style={{ borderBottom: `1px solid ${T.border}`, paddingBottom: 6 }}>
              <Col gap={4}>
                <span style={{ fontSize: 12, fontWeight: 600 }}>{n.title || n.id}</span>
                <Row gap={5} wrap>
                  {n.sources?.graph && <Badge tone="info">Graph {n.graphScore?.toFixed(2)}</Badge>}
                  {n.sources?.vector && <Badge tone="success">Vector {n.vectorScore?.toFixed(2)}</Badge>}
                  <Badge>Hybrid {n.hybridScore?.toFixed(2)}</Badge>
                  {n.type && <Badge>{n.type}</Badge>}
                </Row>
              </Col>
            </div>
          ))}
      </Col>
    </div>
  );
};

// ============================================================================
// SECURITY BADGE
// ============================================================================
const SecurityBadge = ({ security }) => {
  if (!security?.pii_scanned) return null;
  const found = security.pii_findings || 0;
  return (
    <Row gap={6} wrap>
      <Badge tone={found > 0 ? 'warning' : 'success'}>
        {found > 0 ? `🔒 ${found} PII redacted` : '🔒 PII scan clean'}
      </Badge>
      {(security.pii_types || []).map((t) => (
        <Badge key={t}>{t}</Badge>
      ))}
    </Row>
  );
};

// ============================================================================
// STALENESS WARNING (inline, shown when displaying content)
// ============================================================================
const StalenessWarning = ({ nodeId }) => {
  const [staleness, setStaleness] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!nodeId) return;
    let alive = true;
    call('smart-notif-staleness-check', { nodeId })
      .then((d) => alive && setStaleness(d.staleness))
      .catch(() => {
        /* silent */
      })
      .finally(() => alive && setLoading(false));
    return () => {
      alive = false;
    };
  }, [nodeId]);

  if (loading || !staleness) return null;
  if (staleness.severity === 'fresh') return null;

  const tones = {
    aging: { bg: T.yellowBg, fg: T.yellow, icon: '🟡' },
    stale: { bg: '#FFE0B2', fg: '#E65100', icon: '🟠' },
    critical: { bg: T.redBg, fg: T.red, icon: '🔴' },
  };
  const tone = tones[staleness.severity] || tones.aging;

  return (
    <div
      style={{
        background: tone.bg,
        border: `1px solid ${tone.fg}33`,
        borderRadius: T.radius,
        padding: 10,
        marginTop: 8,
      }}
    >
      <Row gap={8} align="flex-start">
        <span style={{ fontSize: 18 }}>{tone.icon}</span>
        <Col gap={4} style={{ flex: 1 }}>
          <span style={{ fontSize: 12, fontWeight: 700, color: tone.fg }}>
            This content is {staleness.severity} ({staleness.days_since_update} days old)
          </span>
          <span style={{ fontSize: 11, color: tone.fg }}>
            {staleness.recommendation}
          </span>
          {staleness.affected_issues?.length > 0 && (
            <span style={{ fontSize: 11, color: tone.fg }}>
              Affects: {staleness.affected_issues.slice(0, 3).join(', ')}
              {staleness.affected_issues.length > 3 &&
                ` (+${staleness.affected_issues.length - 3} more)`}
            </span>
          )}
        </Col>
      </Row>
    </div>
  );
};

// ============================================================================
// SMART NOTIFICATION PREFERENCES (Phase 3, Sub-feature 1)
// ============================================================================
const SmartNotificationPrefs = () => {
  const [prefs, setPrefs] = useState(null);
  const [presets, setPresets] = useState({});
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [open, setOpen] = useState(false);

  // 🆕 Slack state
  const [slackConfigured, setSlackConfigured] = useState(false);
  const [slackMasked, setSlackMasked] = useState(null);
  const [slackWebhookInput, setSlackWebhookInput] = useState('');
  const [slackTesting, setSlackTesting] = useState(false);
  const [slackMessage, setSlackMessage] = useState(null); // { type: 'success'|'error', text: '...' }

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [prefsRes, slackRes] = await Promise.all([
        call('smart-notif-prefs-get', {}),
        call('smart-notif-slack-get', {}),
      ]);
      setPrefs(prefsRes.preferences);
      setPresets(prefsRes.presets || {});
      setSlackConfigured(slackRes.configured);
      setSlackMasked(slackRes.webhook_masked);
    } catch (e) {
      console.error('Failed to load smart notif prefs:', e);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (open) load();
  }, [open, load]);

  const applyPreset = async (presetName) => {
    setSaving(true);
    try {
      const d = await call('smart-notif-prefs-set', { preset: presetName });
      setPrefs(d.preferences);
    } catch (e) {
      console.error('Failed to apply preset:', e);
    } finally {
      setSaving(false);
    }
  };

  const toggleEnabled = async () => {
    setSaving(true);
    try {
      const d = await call('smart-notif-prefs-set', { enabled: !prefs.enabled });
      setPrefs(d.preferences);
    } catch (e) {
      console.error('Failed to toggle:', e);
    } finally {
      setSaving(false);
    }
  };

  // 🆕 Toggle Slack opt-in for this user
  const toggleSlack = async () => {
    setSaving(true);
    try {
      const d = await call('smart-notif-prefs-set', { slack_enabled: !prefs.slack_enabled });
      setPrefs(d.preferences);
    } catch (e) {
      console.error('Failed to toggle Slack:', e);
    } finally {
      setSaving(false);
    }
  };

  // 🆕 Save webhook URL (admin action)
  const saveWebhook = async () => {
    setSaving(true);
    setSlackMessage(null);
    try {
      const d = await call('smart-notif-slack-set', { url: slackWebhookInput });
      setSlackConfigured(d.configured);
      setSlackMasked(d.webhook_masked);
      setSlackWebhookInput('');
      setSlackMessage({ type: 'success', text: 'Webhook saved!' });
    } catch (e) {
      setSlackMessage({ type: 'error', text: e.message });
    } finally {
      setSaving(false);
    }
  };

  // 🆕 Send test message
  const testWebhook = async () => {
    setSlackTesting(true);
    setSlackMessage(null);
    try {
      await call('smart-notif-slack-test', {});
      setSlackMessage({ type: 'success', text: 'Test message sent! Check your Slack channel.' });
    } catch (e) {
      setSlackMessage({ type: 'error', text: e.message });
    } finally {
      setSlackTesting(false);
    }
  };

  if (loading) {
    return (
      <div style={S.sunken}>
        <Row gap={8}>
          <Spinner size={14} />
          <span style={S.small}>Loading preferences…</span>
        </Row>
      </div>
    );
  }

  const thresholdPercent = Math.round((prefs?.threshold || 0.5) * 100);
  const currentPreset =
    thresholdPercent >= 65 ? 'low' :
    thresholdPercent >= 45 ? 'medium' : 'high';

  return (
    <div style={S.sunken}>
      <Col gap={10}>
        <Row justify="space-between" align="center">
          <Row gap={8} align="center">
            <span style={S.label}>🔔 Smart Notifications</span>
            <button style={S.linkBtn} onClick={() => setOpen((v) => !v)}>
              {open ? '▾ Hide' : '▸ Configure'}
            </button>
          </Row>
          <Badge tone={prefs?.enabled ? 'success' : 'neutral'}>
            {prefs?.enabled ? 'Enabled' : 'Disabled'}
          </Badge>
        </Row>

        {open && (
          <Col gap={12}>
            <span style={S.small}>
              Get notified when content you depend on changes.
            </span>

            {/* Enable/Disable toggle */}
            <Row justify="space-between" align="center">
              <span style={{ fontSize: 13, fontWeight: 600 }}>
                Enable smart notifications
              </span>
              <Button
                tone={prefs?.enabled ? 'default' : 'primary'}
                onClick={toggleEnabled}
                disabled={saving}
              >
                {prefs?.enabled ? 'Disable' : 'Enable'}
              </Button>
            </Row>

            {/* Sensitivity presets */}
            {prefs?.enabled && (
              <Col gap={6}>
                <span style={{ fontSize: 12, fontWeight: 700 }}>Sensitivity</span>
                <Row gap={6}>
                  {Object.entries(presets).map(([name, info]) => (
                    <button
                      key={name}
                      onClick={() => applyPreset(name)}
                      disabled={saving}
                      style={{
                        flex: 1,
                        background: currentPreset === name ? T.blue : T.surface,
                        color: currentPreset === name ? '#fff' : T.text,
                        border: `1px solid ${T.border}`,
                        borderRadius: 4,
                        padding: '8px 10px',
                        cursor: saving ? 'not-allowed' : 'pointer',
                        textAlign: 'left',
                        opacity: saving ? 0.6 : 1,
                      }}
                    >
                      <div style={{ fontSize: 12, fontWeight: 700, textTransform: 'capitalize' }}>
                        {name}
                      </div>
                      <div style={{ fontSize: 10, opacity: 0.8, marginTop: 2 }}>
                        {info.description}
                      </div>
                    </button>
                  ))}
                </Row>
                <span style={{ fontSize: 11, color: T.faint }}>
                  Current threshold: {thresholdPercent}%
                </span>
              </Col>
            )}

            {/* ============================================ */}
            {/* 🆕 SLACK INTEGRATION                          */}
            {/* ============================================ */}
            {prefs?.enabled && (
              <>
                <Divider />

                <Col gap={8}>
                  <Row gap={8} align="center">
                    <span style={{ fontSize: 16 }}>💬</span>
                    <span style={{ fontSize: 13, fontWeight: 700 }}>Slack Integration</span>
                    {slackConfigured && (
                      <Badge tone="success">Webhook configured</Badge>
                    )}
                  </Row>

                  {/* User opt-in */}
                  <Row justify="space-between" align="center">
                    <Col gap={2}>
                      <span style={{ fontSize: 13, fontWeight: 600 }}>
                        Receive notifications in Slack
                      </span>
                      <span style={{ fontSize: 11, color: T.faint }}>
                        Get smart notifications posted to your team's Slack channel
                      </span>
                    </Col>
                    <Button
                      tone={prefs?.slack_enabled ? 'default' : 'primary'}
                      onClick={toggleSlack}
                      disabled={saving || !slackConfigured}
                    >
                      {prefs?.slack_enabled ? 'Disable' : 'Enable'}
                    </Button>
                  </Row>

                  {!slackConfigured && (
                    <div style={{
                      background: T.yellowBg,
                      borderRadius: 4,
                      padding: 8,
                      fontSize: 12,
                      color: T.yellow,
                    }}>
                      ⚠️ Your admin needs to configure a Slack webhook URL before you can opt in.
                    </div>
                  )}

                  {/* Admin: configure webhook */}
                  <Col gap={6}>
                    <span style={{ fontSize: 12, fontWeight: 700 }}>
                      🔧 Admin: Slack Webhook URL
                    </span>
                    {slackMasked && (
                      <span style={{ fontSize: 11, color: T.faint, fontFamily: T.mono }}>
                        Current: {slackMasked}
                      </span>
                    )}
                    <input
                      type="url"
                      value={slackWebhookInput}
                      onChange={(e) => setSlackWebhookInput(e.target.value)}
                      placeholder="https://hooks.slack.com/services/T.../B.../xxx..."
                      style={S.input}
                    />
                    <Row gap={6}>
                      <Button
                        tone="primary"
                        onClick={saveWebhook}
                        disabled={saving || !slackWebhookInput.trim()}
                      >
                        {saving ? 'Saving…' : 'Save Webhook'}
                      </Button>
                      <Button
                        tone="default"
                        onClick={testWebhook}
                        disabled={slackTesting || !slackConfigured}
                      >
                        {slackTesting ? 'Sending…' : 'Send Test'}
                      </Button>
                      {slackConfigured && (
                        <Button
                          tone="danger"
                          onClick={async () => {
                            if (window.confirm('Clear the Slack webhook URL?')) {
                              await call('smart-notif-slack-set', { url: '' });
                              setSlackConfigured(false);
                              setSlackMasked(null);
                            }
                          }}
                        >
                          Clear
                        </Button>
                      )}
                    </Row>
                    {slackMessage && (
                      <span style={{
                        fontSize: 12,
                        color: slackMessage.type === 'success' ? T.green : T.red,
                      }}>
                        {slackMessage.type === 'success' ? '✅' : '❌'} {slackMessage.text}
                      </span>
                    )}
                    <span style={{ fontSize: 11, color: T.faint }}>
                      💡 To create a webhook: Slack → Your channel → Settings → Integrations → Add an Incoming Webhook
                    </span>
                  </Col>
                </Col>
              </>
            )}

            {/* ============================================ */}
            {/* 🆕 DIGEST MODE                                */}
            {/* ============================================ */}
            <Divider />

            <Col gap={8}>
              <Row gap={8} align="center">
                <span style={{ fontSize: 16 }}>📬</span>
                <span style={{ fontSize: 13, fontWeight: 700 }}>Delivery Schedule</span>
                <Badge tone={prefs?.delivery_mode === 'immediate' ? 'info' : 'purple'}>
                  {prefs?.delivery_mode || 'immediate'}
                </Badge>
              </Row>

              <span style={{ fontSize: 11, color: T.faint }}>
                Choose how often you receive Slack notifications. In-app notifications
                (in the bell) are always immediate.
              </span>

              {/* Delivery mode selector */}
              <Row gap={6}>
                {[
                  { v: 'immediate', l: '⚡ Immediate', d: 'Real-time Slack messages' },
                  { v: 'daily', l: '📅 Daily', d: 'Once per day at your chosen time' },
                  { v: 'weekly', l: '📆 Weekly', d: 'Once per week on your chosen day' },
                  { v: 'off', l: '🔕 Off', d: 'No Slack notifications' },
                ].map((mode) => (
                  <button
                    key={mode.v}
                    onClick={async () => {
                      setSaving(true);
                      try {
                        const d = await call('smart-notif-prefs-set', { delivery_mode: mode.v });
                        setPrefs(d.preferences);
                      } catch (e) {
                        console.error('Failed to set delivery mode:', e);
                      } finally {
                        setSaving(false);
                      }
                    }}
                    disabled={saving}
                    style={{
                      flex: 1,
                      background: prefs?.delivery_mode === mode.v ? T.purple : T.surface,
                      color: prefs?.delivery_mode === mode.v ? '#fff' : T.text,
                      border: `1px solid ${T.border}`,
                      borderRadius: 4,
                      padding: '8px 10px',
                      cursor: saving ? 'not-allowed' : 'pointer',
                      textAlign: 'left',
                      opacity: saving ? 0.6 : 1,
                    }}
                  >
                    <div style={{ fontSize: 12, fontWeight: 700 }}>{mode.l}</div>
                    <div style={{ fontSize: 10, opacity: 0.8, marginTop: 2 }}>{mode.d}</div>
                  </button>
                ))}
              </Row>

              {/* Digest schedule config (only shown for daily/weekly) */}
              {(prefs?.delivery_mode === 'daily' || prefs?.delivery_mode === 'weekly') && (
                <Col gap={8}>
                  <Row gap={8}>
                    <Col gap={2} style={{ flex: 1 }}>
                      <span style={{ fontSize: 11, fontWeight: 700 }}>Time (your local)</span>
                      <input
                        type="time"
                        value={prefs?.digest_time || '09:00'}
                        onChange={async (e) => {
                          try {
                            const d = await call('smart-notif-prefs-set', { digest_time: e.target.value });
                            setPrefs(d.preferences);
                          } catch (err) {
                            console.error('Failed to set digest time:', err);
                          }
                        }}
                        style={S.input}
                      />
                    </Col>

                    {prefs?.delivery_mode === 'weekly' && (
                      <Col gap={2} style={{ flex: 1 }}>
                        <span style={{ fontSize: 11, fontWeight: 700 }}>Day</span>
                        <select
                          value={prefs?.digest_day || 'monday'}
                          onChange={async (e) => {
                            try {
                              const d = await call('smart-notif-prefs-set', { digest_day: e.target.value });
                              setPrefs(d.preferences);
                            } catch (err) {
                              console.error('Failed to set digest day:', err);
                            }
                          }}
                          style={S.input}
                        >
                          {['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday'].map((d) => (
                            <option key={d} value={d}>{d.charAt(0).toUpperCase() + d.slice(1)}</option>
                          ))}
                        </select>
                      </Col>
                    )}

                    <Col gap={2} style={{ flex: 1 }}>
                      <span style={{ fontSize: 11, fontWeight: 700 }}>Timezone</span>
                      <input
                        type="text"
                        value={prefs?.timezone || 'UTC'}
                        onChange={async (e) => {
                          try {
                            const d = await call('smart-notif-prefs-set', { timezone: e.target.value });
                            setPrefs(d.preferences);
                          } catch (err) {
                            console.error('Failed to set timezone:', err);
                          }
                        }}
                        placeholder="e.g., America/New_York"
                        style={S.input}
                      />
                    </Col>
                  </Row>

                  {/* Preview button */}
                  <Button
                    tone="default"
                    onClick={async () => {
                      try {
                        const d = await call('smart-notif-digest-preview', {
                          delivery_mode: prefs.delivery_mode,
                        });
                        const digest = d.digest;
                        if (digest.total_changes === 0) {
                          alert('Your digest queue is empty. Nothing to preview yet!');
                        } else {
                          alert(
                            `Preview: ${digest.unique_nodes} node(s), ` +
                            `${digest.total_changes} change(s), ` +
                            `affecting ${digest.total_affected_issues} issue(s).\n\n` +
                            `Top changes:\n` +
                            digest.groups.slice(0, 3).map(g =>
                              `• ${g.node_title} (${g.change_count} change(s), ${Math.round(g.max_magnitude * 100)}% magnitude)`
                            ).join('\n')
                          );
                        }
                      } catch (e) {
                        alert('Preview failed: ' + e.message);
                      }
                    }}
                  >
                    🔍 Preview Next Digest
                  </Button>
                </Col>
              )}
            </Col>
          </Col>
        )}
      </Col>
    </div>
  );
};

// ============================================================================
// STALENESS WARNING (inline, shown when displaying content)
// ============================================================================
const StalenessWarning = ({ nodeId }) => {
  const [staleness, setStaleness] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!nodeId) return;
    let alive = true;
    call('smart-notif-staleness-check', { nodeId })
      .then((d) => alive && setStaleness(d.staleness))
      .catch(() => {
        /* silent — non-critical feature */
      })
      .finally(() => alive && setLoading(false));
    return () => {
      alive = false;
    };
  }, [nodeId]);

  if (loading || !staleness) return null;
  if (staleness.severity === 'fresh') return null;

  const tones = {
    aging: { bg: T.yellowBg, fg: T.yellow, icon: '🟡' },
    stale: { bg: '#FFE0B2', fg: '#E65100', icon: '🟠' },
    critical: { bg: T.redBg, fg: T.red, icon: '🔴' },
  };
  const tone = tones[staleness.severity] || tones.aging;

  return (
    <div
      style={{
        background: tone.bg,
        border: `1px solid ${tone.fg}33`,
        borderRadius: T.radius,
        padding: 10,
        marginTop: 8,
      }}
    >
      <Row gap={8} align="flex-start">
        <span style={{ fontSize: 18 }}>{tone.icon}</span>
        <Col gap={4} style={{ flex: 1 }}>
          <span style={{ fontSize: 12, fontWeight: 700, color: tone.fg }}>
            This content is {staleness.severity} ({staleness.days_since_update} days old)
          </span>
          <span style={{ fontSize: 11, color: tone.fg }}>
            {staleness.recommendation}
          </span>
          {staleness.affected_issues?.length > 0 && (
            <span style={{ fontSize: 11, color: tone.fg }}>
              Affects: {staleness.affected_issues.slice(0, 3).join(', ')}
              {staleness.affected_issues.length > 3 &&
                ` (+${staleness.affected_issues.length - 3} more)`}
            </span>
          )}
        </Col>
      </Row>
    </div>
  );
};

// ============================================================================
// STALENESS REPORT VIEWER
// ============================================================================
const StalenessReport = () => {
  const [report, setReport] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [open, setOpen] = useState(false);

  const load = useCallback(async (forceRefresh = false) => {
    setLoading(true);
    setError(null);
    try {
      const d = await call('smart-notif-staleness-report', { forceRefresh });
      setReport(d);
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (open) load();
  }, [open, load]);

  const severityColors = {
    fresh: T.green,
    aging: '#FFAB00',
    stale: '#FF8B00',
    critical: T.red,
  };

  return (
    <div style={S.sunken}>
      <Col gap={10}>
        <Row justify="space-between" align="center">
          <Row gap={8} align="center">
            <span style={S.label}>🕰️ Knowledge Hygiene</span>
            <button style={S.linkBtn} onClick={() => setOpen((v) => !v)}>
              {open ? '▾ Hide' : '▸ Show'}
            </button>
          </Row>
          {open && (
            <Button
              tone="subtle"
              onClick={() => load(true)}
              disabled={loading}
            >
              {loading ? 'Refreshing…' : '🔄 Refresh'}
            </Button>
          )}
        </Row>

        {open && (
          <Col gap={10}>
            {error && (
              <div style={{ background: T.redBg, borderRadius: 4, padding: 8 }}>
                <span style={{ fontSize: 12, color: T.red }}>{error}</span>
              </div>
            )}

            {loading && !report && (
              <Row gap={8} justify="center">
                <Spinner />
                <span style={S.small}>Scanning content…</span>
              </Row>
            )}

            {report && (
              <>
                {/* Summary stats */}
                <Row gap={8} wrap>
                  {[
                    { label: 'Total', count: report.summary.total_nodes, color: T.text },
                    { label: 'Fresh', count: report.summary.fresh, color: T.green },
                    { label: 'Aging', count: report.summary.aging, color: '#FFAB00' },
                    { label: 'Stale', count: report.summary.stale, color: '#FF8B00' },
                    { label: 'Critical', count: report.summary.critical, color: T.red },
                  ].map((s) => (
                    <div
                      key={s.label}
                      style={{
                        background: T.surface,
                        border: `1px solid ${T.border}`,
                        borderRadius: 4,
                        padding: '6px 10px',
                        minWidth: 80,
                      }}
                    >
                      <div style={{ fontSize: 11, color: T.faint }}>{s.label}</div>
                      <div style={{ fontSize: 16, fontWeight: 700, color: s.color }}>
                        {s.count}
                      </div>
                    </div>
                  ))}
                </Row>

                <span style={{ fontSize: 11, color: T.faint }}>
                  Last updated: {fmtTime(report.generated_at)}
                </span>

                {/* Top recommendations */}
                {report.top_recommendations?.length > 0 && (
                  <Col gap={6}>
                    <span style={{ fontSize: 12, fontWeight: 700 }}>
                      🎯 Top Recommendations
                    </span>
                    {report.top_recommendations.map((rec, idx) => (
                      <div
                        key={idx}
                        style={{
                          background: T.surface,
                          borderLeft: `4px solid ${severityColors[rec.severity]}`,
                          borderRadius: 4,
                          padding: 8,
                        }}
                      >
                        <Col gap={4}>
                          <Row gap={6} align="center">
                            <Badge tone={rec.severity === 'critical' ? 'danger' : 'warning'}>
                              {rec.severity.toUpperCase()}
                            </Badge>
                            <span style={{ fontSize: 13, fontWeight: 600 }}>
                              {rec.title}
                            </span>
                          </Row>
                          <span style={S.small}>{rec.recommendation}</span>
                          {rec.url && (
                            <a
                              href={rec.url}
                              target="_blank"
                              rel="noopener noreferrer"
                              style={{ ...S.linkBtn, fontSize: 11 }}
                            >
                              View source →
                            </a>
                          )}
                        </Col>
                      </div>
                    ))}
                  </Col>
                )}

                {/* Full list */}
                {report.items?.length > 0 && (
                  <Col gap={6}>
                    <span style={{ fontSize: 12, fontWeight: 700 }}>
                      📋 All Stale Items ({report.items.length})
                    </span>
                    <div style={{ maxHeight: 400, overflowY: 'auto' }}>
                      {report.items.slice(0, 20).map((item, idx) => (
                        <div
                          key={idx}
                          style={{
                            background: T.surface,
                            borderLeft: `3px solid ${severityColors[item.severity]}`,
                            borderRadius: 4,
                            padding: 8,
                            marginBottom: 6,
                          }}
                        >
                          <Row justify="space-between" align="flex-start">
                            <Col gap={3} style={{ flex: 1 }}>
                              <Row gap={6} wrap>
                                <Badge
                                  tone={
                                    item.severity === 'critical' ? 'danger' :
                                    item.severity === 'stale' ? 'warning' : 'neutral'
                                  }
                                >
                                  {severity_to_emoji(item.severity)} {item.severity}
                                </Badge>
                                <span style={{ fontSize: 12, fontWeight: 600 }}>
                                  {item.title}
                                </span>
                              </Row>
                              <Row gap={12} wrap>
                                <span style={{ fontSize: 11, color: T.faint }}>
                                  📅 {item.days_since_update} days old
                                </span>
                                <span style={{ fontSize: 11, color: T.faint }}>
                                  📌 {item.reference_count} refs
                                </span>
                                <span style={{ fontSize: 11, color: T.faint }}>
                                  👥 {item.user_count} users
                                </span>
                                <span style={{ fontSize: 11, color: T.faint }}>
                                  🎯 Score: {item.staleness_score}
                                </span>
                              </Row>
                              <span style={{ fontSize: 11, color: T.subtle }}>
                                {item.recommendation}
                              </span>
                            </Col>
                          </Row>
                        </div>
                      ))}
                      {report.items.length > 20 && (
                        <span
                          style={{
                            fontSize: 11,
                            color: T.faint,
                            textAlign: 'center',
                            padding: 8,
                            display: 'block',
                          }}
                        >
                          …and {report.items.length - 20} more items
                        </span>
                      )}
                    </div>
                  </Col>
                )}

                {report.items?.length === 0 && (
                  <div
                    style={{
                      background: T.greenBg,
                      borderRadius: 4,
                      padding: 12,
                      textAlign: 'center',
                    }}
                  >
                    <span style={{ fontSize: 13, color: T.green, fontWeight: 600 }}>
                      ✅ No stale content detected! Your knowledge base is healthy.
                    </span>
                  </div>
                )}
              </>
            )}
          </Col>
        )}
      </Col>
    </div>
  );
};

// ============================================================================
// FEEDBACK (fine-tuning loop)
// ============================================================================
const FeedbackForm = ({ issueKey, summary }) => {
  const [correction, setCorrection] = useState('');
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState(null);

  const send = async (rating) => {
    setBusy(true);
    setErr(null);
    try {
      await call('feedback-resolver', {
        issueKey,
        rating,
        correction,
        originalSummary: summary,
      });
      setSent(true);
    } catch (e) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  };

  if (sent) {
    return (
      <div style={{ background: T.greenBg, borderRadius: T.radius, padding: 10 }}>
        <span style={{ fontSize: 13, color: T.green, fontWeight: 600 }}>
          Thanks — captured as fine-tuning data. 🚀
        </span>
      </div>
    );
  }

  return (
    <div style={S.sunken}>
      <Col gap={8}>
        <span style={S.label}>🧪 Help improve this model</span>
        <textarea
          style={S.textarea}
          value={correction}
          onChange={(e) => setCorrection(e.target.value)}
          placeholder="Missing, wrong, or hallucinated something? Your correction becomes SFT/DPO training data."
        />
        {err && <span style={{ fontSize: 12, color: T.red }}>{err}</span>}
        <Row gap={8}>
          <Button tone="primary" onClick={() => send('up')} disabled={busy}>
            👍 Helpful
          </Button>
          <Button tone="default" onClick={() => send('down')} disabled={busy}>
            👎 Needs work
          </Button>
        </Row>
      </Col>
    </div>
  );
};

// ============================================================================
// WEBHOOK MANAGEMENT UI (Sub-feature 5)
// ============================================================================
const WebhookManager = () => {
  const [webhooks, setWebhooks] = useState([]);
  const [eventTypes, setEventTypes] = useState([]);
  const [maxAllowed, setMaxAllowed] = useState(20);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [open, setOpen] = useState(false);

  // Create/edit modal state
  const [editing, setEditing] = useState(null); // null | 'new' | webhook object
  const [createdSecret, setCreatedSecret] = useState(null); // shown once after create

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [listRes, metaRes] = await Promise.all([
        call('smart-notif-webhooks-list', {}),
        call('smart-notif-webhooks-metadata', {}),
      ]);
      setWebhooks(listRes.webhooks || []);
      setMaxAllowed(listRes.max_allowed || 20);
      setEventTypes(metaRes.event_types || []);
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (open) load();
  }, [open, load]);

  const handleDelete = async (webhookId, name) => {
    if (!window.confirm(`Delete webhook "${name}"? This cannot be undone.`)) return;
    try {
      await call('smart-notif-webhooks-delete', { webhookId });
      await load();
    } catch (e) {
      setError(e.message);
    }
  };

  const handleToggle = async (webhook) => {
    try {
      await call('smart-notif-webhooks-update', {
        webhookId: webhook.id,
        active: !webhook.active,
      });
      await load();
    } catch (e) {
      setError(e.message);
    }
  };

  const handleTest = async (webhook) => {
    try {
      const result = await call('smart-notif-webhooks-test', { webhookId: webhook.id });
      alert(result.success
        ? `✅ Test sent successfully! (Status: ${result.status_code})`
        : `❌ Test failed: ${result.error}`);
    } catch (e) {
      alert('Test failed: ' + e.message);
    }
  };

  const handleRegenSecret = async (webhook) => {
    if (!window.confirm('Regenerate the secret? The old secret will stop working immediately.')) return;
    try {
      const result = await call('smart-notif-webhooks-regen-secret', { webhookId: webhook.id });
      setCreatedSecret({ name: webhook.name, secret: result.secret });
    } catch (e) {
      setError(e.message);
    }
  };

  return (
    <div style={S.sunken}>
      <Col gap={10}>
        <Row justify="space-between" align="center">
          <Row gap={8} align="center">
            <span style={S.label}>🔌 External Webhooks</span>
            <button style={S.linkBtn} onClick={() => setOpen((v) => !v)}>
              {open ? '▾ Hide' : '▸ Configure'}
            </button>
          </Row>
          {open && (
            <Badge tone={webhooks.length >= maxAllowed ? 'danger' : 'neutral'}>
              {webhooks.length}/{maxAllowed}
            </Badge>
          )}
        </Row>

        {open && (
          <Col gap={10}>
            <span style={S.small}>
              Send ContextShip events to external systems (Microsoft Teams, Discord,
              CI/CD pipelines, custom dashboards). Each webhook signs payloads with
              HMAC-SHA256 for verification.
            </span>

            {error && (
              <div style={{ background: T.redBg, borderRadius: 4, padding: 8 }}>
                <span style={{ fontSize: 12, color: T.red }}>{error}</span>
              </div>
            )}

            {loading ? (
              <Row gap={8} justify="center">
                <Spinner />
                <span style={S.small}>Loading webhooks…</span>
              </Row>
            ) : (
              <Col gap={6}>
                {webhooks.map((wh) => (
                  <div
                    key={wh.id}
                    style={{
                      background: T.surface,
                      border: `1px solid ${T.border}`,
                      borderLeft: `4px solid ${wh.active ? T.green : T.faint}`,
                      borderRadius: 4,
                      padding: 10,
                    }}
                  >
                    <Col gap={6}>
                      <Row justify="space-between" align="flex-start">
                        <Col gap={3}>
                          <Row gap={6} align="center">
                            <span style={{ fontSize: 13, fontWeight: 700 }}>{wh.name}</span>
                            <Badge tone={wh.active ? 'success' : 'neutral'}>
                              {wh.active ? 'Active' : 'Disabled'}
                            </Badge>
                          </Row>
                          <span style={{ fontSize: 11, color: T.faint, fontFamily: T.mono }}>
                            {wh.url}
                          </span>
                          <Row gap={4} wrap>
                            {wh.event_types.map((et) => (
                              <Badge key={et} tone="info">{et}</Badge>
                            ))}
                          </Row>
                        </Col>
                      </Row>

                      {/* Delivery stats */}
                      <Row gap={12} wrap>
                        <span style={{ fontSize: 11, color: T.faint }}>
                          ✅ {wh.delivery_stats?.total_successes || 0} successes
                        </span>
                        <span style={{ fontSize: 11, color: T.faint }}>
                          ❌ {wh.delivery_stats?.total_failures || 0} failures
                        </span>
                        {wh.delivery_stats?.last_attempt_at && (
                          <span style={{ fontSize: 11, color: T.faint }}>
                            Last: {fmtTime(wh.delivery_stats.last_attempt_at)}
                          </span>
                        )}
                      </Row>

                      {/* Actions */}
                      <Row gap={6} wrap>
                        <Button
                          tone="subtle"
                          onClick={() => handleToggle(wh)}
                          style={{ fontSize: 11, padding: '4px 8px' }}
                        >
                          {wh.active ? '⏸ Disable' : '▶ Enable'}
                        </Button>
                        <Button
                          tone="subtle"
                          onClick={() => handleTest(wh)}
                          style={{ fontSize: 11, padding: '4px 8px' }}
                        >
                          📤 Send Test
                        </Button>
                        <Button
                          tone="subtle"
                          onClick={() => handleRegenSecret(wh)}
                          style={{ fontSize: 11, padding: '4px 8px' }}
                        >
                          🔑 Regen Secret
                        </Button>
                        <Button
                          tone="subtle"
                          onClick={() => setEditing(wh)}
                          style={{ fontSize: 11, padding: '4px 8px' }}
                        >
                          ✏️ Edit
                        </Button>
                        <Button
                          tone="danger"
                          onClick={() => handleDelete(wh.id, wh.name)}
                          style={{ fontSize: 11, padding: '4px 8px' }}
                        >
                          🗑 Delete
                        </Button>
                      </Row>
                    </Col>
                  </div>
                ))}

                {webhooks.length === 0 && (
                  <div style={{ textAlign: 'center', padding: 16, ...S.small }}>
                    No webhooks configured. Create one to start sending events to external systems.
                  </div>
                )}

                {webhooks.length < maxAllowed && (
                  <Button
                    tone="primary"
                    onClick={() => setEditing('new')}
                    style={{ alignSelf: 'flex-start' }}
                  >
                    + Create Webhook
                  </Button>
                )}
              </Col>
            )}
          </Col>
        )}

        {/* Create/Edit Modal */}
        {editing && (
          <WebhookEditor
            webhook={editing === 'new' ? null : editing}
            eventTypes={eventTypes}
            onClose={() => {
              setEditing(null);
              setCreatedSecret(null);
            }}
            onSaved={(secret) => {
              setEditing(null);
              if (secret) setCreatedSecret(secret);
              load();
            }}
          />
        )}

        {/* Secret display (shown once after create/regen) */}
        {createdSecret && (
          <div
            style={{
              background: T.yellowBg,
              border: `2px solid ${T.yellow}`,
              borderRadius: 6,
              padding: 12,
            }}
          >
            <Col gap={6}>
              <span style={{ fontSize: 13, fontWeight: 700, color: T.yellow }}>
                🔑 Secret for "{createdSecret.name}"
              </span>
              <span style={{ fontSize: 11, color: T.yellow }}>
                ⚠️ Save this secret now. It cannot be retrieved later — only regenerated.
              </span>
              <code
                style={{
                  background: T.surface,
                  padding: 8,
                  borderRadius: 4,
                  fontFamily: T.mono,
                  fontSize: 12,
                  wordBreak: 'break-all',
                  border: `1px solid ${T.border}`,
                }}
              >
                {createdSecret.secret}
              </code>
              <Button
                tone="default"
                onClick={() => {
                  navigator.clipboard.writeText(createdSecret.secret);
                  alert('Secret copied to clipboard!');
                }}
              >
                📋 Copy to Clipboard
              </Button>
              <Button tone="subtle" onClick={() => setCreatedSecret(null)}>
                Dismiss (I've saved it)
              </Button>
            </Col>
          </div>
        )}
      </Col>
    </div>
  );
};

const WebhookEditor = ({ webhook, eventTypes, onClose, onSaved }) => {
  const isEdit = !!webhook;
  const [name, setName] = useState(webhook?.name || '');
  const [url, setUrl] = useState(webhook?.url || '');
  const [selectedTypes, setSelectedTypes] = useState(
    webhook?.event_types || []
  );
  const [active, setActive] = useState(webhook?.active ?? true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  const toggleType = (type) => {
    setSelectedTypes((prev) =>
      prev.includes(type) ? prev.filter((t) => t !== type) : [...prev, type]
    );
  };

  const submit = async () => {
    if (!name.trim() || !url.trim()) {
      setError('Name and URL are required');
      return;
    }
    if (selectedTypes.length === 0) {
      setError('Select at least one event type');
      return;
    }

    setBusy(true);
    setError(null);
    try {
      if (isEdit) {
        await call('smart-notif-webhooks-update', {
          webhookId: webhook.id,
          name: name.trim(),
          url: url.trim(),
          eventTypes: selectedTypes,
          active,
        });
        onSaved(null);
      } else {
        const result = await call('smart-notif-webhooks-create', {
          name: name.trim(),
          url: url.trim(),
          eventTypes: selectedTypes,
          active,
        });
        onSaved({ name: name.trim(), secret: result.secret });
      }
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div style={S.overlay}>
      <div style={S.modal}>
        <Col gap={12}>
          <Row justify="space-between">
            <h2 style={{ margin: 0, fontSize: 18 }}>
              {isEdit ? '✏️ Edit Webhook' : '🔌 Create Webhook'}
            </h2>
            <button style={S.linkBtn} onClick={onClose}>✕ Close</button>
          </Row>

          {error && (
            <div style={{ background: T.redBg, borderRadius: 4, padding: 8 }}>
              <span style={{ fontSize: 12, color: T.red }}>{error}</span>
            </div>
          )}

          <Col gap={4}>
            <span style={{ fontSize: 12, fontWeight: 700 }}>Webhook Name *</span>
            <input
              type="text"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g., Engineering Team's Discord"
              style={S.input}
            />
          </Col>

          <Col gap={4}>
            <span style={{ fontSize: 12, fontWeight: 700 }}>URL (HTTPS only) *</span>
            <input
              type="url"
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              placeholder="https://your-service.com/webhook"
              style={S.input}
            />
            <span style={{ fontSize: 11, color: T.faint }}>
              ⚠️ Must use HTTPS for security. ContextShip will POST JSON payloads here.
            </span>
          </Col>

          <Col gap={4}>
            <span style={{ fontSize: 12, fontWeight: 700 }}>Event Types *</span>
            <span style={{ fontSize: 11, color: T.faint }}>
              Select which events this webhook should receive:
            </span>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, 1fr)', gap: 6 }}>
              {eventTypes.map((type) => (
                <label
                  key={type}
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: 6,
                    padding: '6px 8px',
                    background: selectedTypes.includes(type) ? T.blueBg : T.sunken,
                    border: `1px solid ${selectedTypes.includes(type) ? T.blue : T.border}`,
                    borderRadius: 4,
                    cursor: 'pointer',
                    fontSize: 12,
                  }}
                >
                  <input
                    type="checkbox"
                    checked={selectedTypes.includes(type)}
                    onChange={() => toggleType(type)}
                  />
                  <code style={{ fontFamily: T.mono }}>{type}</code>
                </label>
              ))}
            </div>
          </Col>

          {!isEdit && (
            <div style={{ background: T.blueBg, borderRadius: 4, padding: 10 }}>
              <span style={{ fontSize: 12, color: T.blue }}>
                💡 After creation, you'll receive a <strong>shared secret</strong>.
                Use it to verify incoming payloads via HMAC-SHA256 signature.
                The secret is shown <strong>only once</strong> — save it immediately.
              </span>
            </div>
          )}

          <Row justify="flex-end" gap={8}>
            <Button tone="subtle" onClick={onClose}>Cancel</Button>
            <Button
              tone="primary"
              onClick={submit}
              disabled={busy || !name.trim() || !url.trim() || selectedTypes.length === 0}
            >
              {busy ? 'Saving…' : isEdit ? 'Update Webhook' : 'Create Webhook'}
            </Button>
          </Row>
        </Col>
      </div>
    </div>
  );
};

// ============================================================================
// MAIN APP
// ============================================================================
export const App = () => {
  const [ctx, setCtx] = useState(null);
  const [ctxError, setCtxError] = useState(null);
  const [pendingTemplate, setPendingTemplate] = useState(null);

  useEffect(() => {
    let alive = true;
    view
      .getContext()
      .then((c) => alive && setCtx(c))
      .catch((e) => alive && setCtxError(e.message));
    return () => {
      alive = false;
    };
  }, []);

  const issueKey = ctx?.extension?.issue?.key || null;
  const currentUser = ctx?.accountId
    ? {
        accountId: ctx.accountId,
        displayName: ctx.accountId,
      }
    : { accountId: 'unknown', displayName: 'Unknown' };

  const { content, status, meta, streamId, error, restart } = useStream(issueKey, !!issueKey);

  // Split pre-processor context from final brief on the "---" separator
  const parts = content.split('\n---');
  const preProcessor = parts.length > 1 ? parts[0] : '';
  const brief = parts.length > 1 ? parts.slice(1).join('\n---') : content;

  if (ctxError) {
    return (
      <div style={{ padding: 12, ...S.body }}>
        <span style={{ color: T.red }}>Could not load Jira context: {ctxError}</span>
      </div>
    );
  }

  if (!ctx) {
    return (
      <div style={{ padding: 16, textAlign: 'center' }}>
        <Spinner size={20} />
      </div>
    );
  }

  if (!issueKey) {
    return <div style={{ padding: 12, ...S.small }}>Open a Jira issue to see ContextShip analysis.</div>;
  }

  return (
    <div style={{ padding: 12, fontFamily: '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif', color: T.text }}>
      <style>{`
        @keyframes cs-spin { to { transform: rotate(360deg); } }
        @keyframes cs-blink { 0%,50% { opacity: 1 } 51%,100% { opacity: 0 } }
      `}</style>

      <Col gap={12}>
        {/* HEADER */}
        <Row justify="space-between" align="flex-start">
          <Col gap={6}>
            <Row gap={8}>
              <span style={{ fontSize: 15, fontWeight: 700 }}>🧠 ContextShip</span>
              <Badge tone="info">{issueKey}</Badge>
            </Row>
            <Row gap={5} wrap>
              <Badge tone={status === 'done' ? 'success' : status === 'error' ? 'danger' : 'info'}>
                {status === 'streaming'
                  ? '⚡ Streaming'
                  : status === 'done'
                  ? '✓ Complete'
                  : status === 'error'
                  ? '✕ Error'
                  : 'Idle'}
              </Badge>
              <Badge>Hybrid RAG</Badge>
              <Badge>Vision</Badge>
              <Badge>Auto-actions</Badge>
            </Row>
          </Col>
          <NotificationBell />
        </Row>

        <Divider />

        {/* ERROR */}
        {status === 'error' && (
          <div style={{ background: T.redBg, borderRadius: T.radius, padding: 12 }}>
            <Col gap={8}>
              <span style={{ fontSize: 13, color: T.red }}>{error || 'Generation failed.'}</span>
              <Button onClick={restart}>Retry</Button>
            </Col>
          </div>
        )}

        {/* SECURITY */}
        <SecurityBadge security={meta?.security} />

        {/* PRE-PROCESSOR TRANSPARENCY */}
        {preProcessor.trim() && (
          <div style={S.sunken}>
            <Col gap={6}>
              <span style={S.label}>⚙️ Compressed context (fast LLM)</span>
              <div style={{ fontFamily: T.mono, fontSize: 12 }}>
                <Markdown>{preProcessor}</Markdown>
              </div>
            </Col>
          </div>
        )}

        {/* MAIN BRIEF */}
        {brief.trim() ? (
          <div style={S.card}>
            <Markdown>{brief}</Markdown>
            {status === 'streaming' && (
              <span
                style={{
                  display: 'inline-block',
                  width: 7,
                  height: 15,
                  background: T.blue,
                  marginLeft: 2,
                  verticalAlign: 'text-bottom',
                  animation: 'cs-blink 1s infinite',
                }}
              />
            )}

            {/* 🆕 STALENESS WARNINGS — shown for each referenced node that's stale */}
            {meta?.retrieval?.topNodes?.slice(0, 3).map((n) => (
              <StalenessWarning key={n.id} nodeId={n.id} />
            ))}
          </div>
        ) : (
          status === 'streaming' && (
            <Row gap={8}>
              <Spinner />
              <span style={S.small}>Traversing the Teamwork Graph…</span>
            </Row>
          )
        )}

        {/* RETRIEVAL + AUTOMATION */}
        {status === 'done' && (
          <>
            <RetrievalPanel retrieval={meta?.retrieval} />
            <AutomationBadge automation={meta?.automation} />
          </>
        )}

        {/* COLLABORATION */}
        {status === 'done' && (
          <>
            <Divider />
            <AnnotationList
              issueKey={issueKey}
              targetId={streamId || issueKey}
              targetType="summary"
              streamId={streamId}
              currentUser={currentUser}
            />
            <DiscussionThread
              issueKey={issueKey}
              streamId={streamId}
              currentUser={currentUser}
              pendingTemplate={pendingTemplate}
              onTemplateConsumed={() => setPendingTemplate(null)}
            />
            <Divider />
            <TemplatesLibrary
              currentUser={currentUser}
              onApplyTemplate={(rendered) => setPendingTemplate(rendered)}
            />
            <Divider />
            <StalenessReport />
            <Divider />
            <WebhookManager />
            <Divider />
            <SmartNotificationPrefs />
            <Divider />
            <FeedbackForm issueKey={issueKey} summary={brief} />
          </>
        )}
      </Col>
    </div>
  );
};

export default App;