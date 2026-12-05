import React, { useEffect, useState } from 'react';
import { invoke } from '@forge/bridge';
import {
  Text, Heading, Box, Stack, Spinner, Badge, Divider, Button, Select
} from '@forge/react';

// ==========================================
// SEVERITY CONFIG
// ==========================================
const SEVERITY_CONFIG = {
  info: { icon: 'ℹ️', color: 'color.background.information', appearance: 'default' },
  warning: { icon: '⚠️', color: 'color.background.warning', appearance: 'warning' },
  error: { icon: '❌', color: 'color.background.danger', appearance: 'removed' },
  critical: { icon: '🚨', color: 'color.background.danger', appearance: 'removed' }
};

// ==========================================
// AUDIT EVENT ROW
// ==========================================
const AuditEventRow = ({ event }) => {
  const config = SEVERITY_CONFIG[event.severity] || SEVERITY_CONFIG.info;
  
  return (
    <Box 
      padding="space.100" 
      backgroundColor="color.background.neutral"
      style={{ borderRadius: '6px', marginBottom: '6px', borderLeft: `3px solid` }}
    >
      <Stack space="space.050" alignInline="space-between">
        <Stack space="space.050" alignInline="start">
          <Text size="medium">{config.icon}</Text>
          <Badge appearance={config.appearance}>{event.event_type}</Badge>
          <Text size="small" weight="bold">{event.action}</Text>
        </Stack>
        <Text size="xsmall" appearance="subtle">
          {new Date(event.timestamp).toLocaleString()}
        </Text>
      </Stack>
      
      <Stack space="space.100" style={{ marginTop: '6px' }}>
        <Text size="xsmall" appearance="subtle">
          <strong>Actor:</strong> {event.actor}
        </Text>
        <Text size="xsmall" appearance="subtle">
          <strong>Resource:</strong> {event.resource}
        </Text>
        {event.details && Object.keys(event.details).length > 0 && (
          <Box padding="space.050" style={{ 
            backgroundColor: 'color.backgroundneutral',
            borderRadius: '4px',
            marginTop: '4px'
          }}>
            <Text size="xsmall" as="pre" style={{ 
              fontFamily: 'monospace', 
              whiteSpace: 'pre-wrap',
              fontSize: '10px',
              margin: 0
            }}>
              {JSON.stringify(event.details, null, 2)}
            </Text>
          </Box>
        )}
      </Stack>
      
      <Text size="xsmall" appearance="subtle" style={{ marginTop: '4px', fontFamily: 'monospace' }}>
        Hash: {event.hash?.substring(0, 16)}...
      </Text>
    </Box>
  );
};

// ==========================================
// MAIN SECURITY DASHBOARD
// ==========================================
export const SecurityDashboard = () => {
  const [events, setEvents] = useState([]);
  const [summary, setSummary] = useState(null);
  const [chainStatus, setChainStatus] = useState(null);
  const [loading, setLoading] = useState(true);
  const [selectedDate, setSelectedDate] = useState(
    new Date().toISOString().split('T')[0]
  );
  const [filterType, setFilterType] = useState('');
  const [filterSeverity, setFilterSeverity] = useState('');
  
  const fetchData = async () => {
    try {
      setLoading(true);
      
      // Fetch events
      const eventsRes = await invoke('audit-log-viewer', {
        date: selectedDate,
        eventType: filterType || undefined,
        severity: filterSeverity || undefined,
        action: 'query',
        limit: 200
      });
      const eventsParsed = typeof eventsRes.body === 'string' 
        ? JSON.parse(eventsRes.body) 
        : eventsRes.body;
      
      if (eventsParsed.success) {
        setEvents(eventsParsed.data.events || []);
      }
      
      // Fetch summary
      const summaryRes = await invoke('audit-log-viewer', {
        date: selectedDate,
        action: 'summary'
      });
      const summaryParsed = typeof summaryRes.body === 'string'
        ? JSON.parse(summaryRes.body)
        : summaryRes.body;
      
      if (summaryParsed.success) {
        setSummary(summaryParsed.data);
      }
      
      // Verify chain integrity
      const chainRes = await invoke('audit-log-viewer', {
        date: selectedDate,
        action: 'verify'
      });
      const chainParsed = typeof chainRes.body === 'string'
        ? JSON.parse(chainRes.body)
        : chainRes.body;
      
      if (chainParsed.success) {
        setChainStatus(chainParsed.data);
      }
      
    } catch (err) {
      console.error('Security dashboard error:', err);
    } finally {
      setLoading(false);
    }
  };
  
  useEffect(() => {
    fetchData();
  }, [selectedDate, filterType, filterSeverity]);
  
  if (loading) {
    return (
      <Box padding="space.400">
        <Stack space="space.200" alignInline="center">
          <Spinner size="large" />
          <Text appearance="subtle">Loading security data...</Text>
        </Stack>
      </Box>
    );
  }
  
  return (
    <Box padding="space.300" style={{ maxWidth: '1200px', margin: '0 auto' }}>
      <Stack space="space.300">
        
        {/* HEADER */}
        <Stack space="space.100" alignInline="space-between">
          <Box>
            <Heading level="h1">🔒 ContextShip Security Dashboard</Heading>
            <Text appearance="subtle">
              PII Detection • Audit Logging • Chain Integrity
            </Text>
          </Box>
          <Stack space="space.100" alignInline="end">
            <input
              type="date"
              value={selectedDate}
              onChange={(e) => setSelectedDate(e.target.value)}
              style={{
                padding: '8px',
                borderRadius: '4px',
                border: '1px solid #DFE1E6',
                fontSize: '14px'
              }}
            />
            <Button appearance="default" onClick={fetchData}>
              🔄 Refresh
            </Button>
          </Stack>
        </Stack>
        
        <Divider />
        
        {/* CHAIN INTEGRITY STATUS */}
        {chainStatus && (
          <Box 
            padding="space.200"
            backgroundColor={chainStatus.valid ? 'color.background.success' : 'color.background.danger'}
            style={{ borderRadius: '8px' }}
          >
            <Stack space="space.050" alignInline="start">
              <Stack space="space.050" alignInline="start">
                <Text size="large">{chainStatus.valid ? '✅' : '⚠️'}</Text>
                <Heading level="h3" style={{ margin: 0 }}>
                  Audit Log Chain Integrity: {chainStatus.valid ? 'VERIFIED' : 'BROKEN'}
                </Heading>
              </Stack>
              <Text size="small">{chainStatus.message}</Text>
              <Text size="xsmall" appearance="subtle">
                {chainStatus.count} events verified
              </Text>
            </Stack>
          </Box>
        )}
        
        {/* SUMMARY CARDS */}
        {summary && (
          <Box style={{ 
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))',
            gap: '12px'
          }}>
            <Box padding="space.200" backgroundColor="color.background.neutral" style={{ borderRadius: '8px' }}>
              <Text size="small" appearance="subtle">Total Events</Text>
              <Heading level="h2" style={{ margin: 0 }}>{summary.total}</Heading>
            </Box>
            
            <Box padding="space.200" backgroundColor="color.background.neutral" style={{ borderRadius: '8px' }}>
              <Text size="small" appearance="subtle">Critical/Errors</Text>
              <Heading level="h2" style={{ margin: 0, color: '#FF5630' }}>
                {(summary.by_severity?.critical || 0) + (summary.by_severity?.error || 0)}
              </Heading>
            </Box>
            
            <Box padding="space.200" backgroundColor="color.background.neutral" style={{ borderRadius: '8px' }}>
              <Text size="small" appearance="subtle">Warnings</Text>
              <Heading level="h2" style={{ margin: 0, color: '#FFAB00' }}>
                {summary.by_severity?.warning || 0}
              </Heading>
            </Box>
            
            <Box padding="space.200" backgroundColor="color.background.neutral" style={{ borderRadius: '8px' }}>
              <Text size="small" appearance="subtle">Unique Actors</Text>
              <Heading level="h2" style={{ margin: 0 }}>
                {Object.keys(summary.by_actor || {}).length}
              </Heading>
            </Box>
          </Box>
        )}
        
        <Divider />
        
        {/* FILTERS */}
        <Stack space="space.100" alignInline="start">
          <Text weight="bold" size="small">Filters:</Text>
          <Stack space="space.100">
            <Select
              label="Event Type"
              value={filterType}
              onChange={(e) => setFilterType(e.target.value)}
            >
              <option value="">All Types</option>
              <option value="request_received">Request Received</option>
              <option value="request_completed">Request Completed</option>
              <option value="request_failed">Request Failed</option>
              <option value="pii_detected">PII Detected</option>
              <option value="pii_redacted">PII Redacted</option>
              <option value="action_executed">Action Executed</option>
              <option value="action_skipped">Action Skipped</option>
              <option value="feedback_submitted">Feedback Submitted</option>
            </Select>
            
            <Select
              label="Severity"
              value={filterSeverity}
              onChange={(e) => setFilterSeverity(e.target.value)}
            >
              <option value="">All Severities</option>
              <option value="info">Info</option>
              <option value="warning">Warning</option>
              <option value="error">Error</option>
              <option value="critical">Critical</option>
            </Select>
          </Stack>
        </Stack>
        
        <Divider />
        
        {/* EVENT BREAKDOWN */}
        {summary?.by_type && (
          <Box>
            <Heading level="h3">📊 Event Breakdown</Heading>
            <Box padding="space.150" backgroundColor="color.background.neutral" style={{ borderRadius: '8px' }}>
              {Object.entries(summary.by_type).map(([type, count]) => (
                <Box key={type} style={{ 
                  display: 'flex', 
                  justifyContent: 'space-between',
                  padding: '6px 0',
                  borderBottom: '1px solid #DFE1E6'
                }}>
                  <Text size="small">{type}</Text>
                  <Badge appearance="default">{count}</Badge>
                </Box>
              ))}
            </Box>
          </Box>
        )}
        
        <Divider />
        
        {/* EVENT LIST */}
        <Box>
          <Heading level="h3">📋 Audit Events ({events.length})</Heading>
          <Box style={{ marginTop: '12px', maxHeight: '600px', overflowY: 'auto' }}>
            {events.length > 0 ? (
              events.map((event, idx) => (
                <AuditEventRow key={idx} event={event} />
              ))
            ) : (
              <Text appearance="subtle">No events found for the selected filters.</Text>
            )}
          </Box>
        </Box>
        
      </Stack>
    </Box>
  );
};

export default SecurityDashboard;