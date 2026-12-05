import React, { useEffect, useState } from 'react';
import { invoke } from '@forge/bridge';
import {
  Text,
  Heading,
  Box,
  Stack,
  Spinner,
  Badge,
  Divider,
  Button,
  Select
} from '@forge/react';

// ==========================================
// HELPER COMPONENTS
// ==========================================

const MetricCard = ({ title, value, subtitle, color = 'default', icon }) => {
  const colorMap = {
    default: 'color.text.default',
    success: 'color.text.success',
    warning: 'color.text.warning',
    danger: 'color.text.danger',
    subtle: 'color.text.subtle'
  };

  return (
    <Box
      padding="space.200"
      backgroundColor="color.background.neutral"
      style={{ borderRadius: '8px', minWidth: '160px', flex: '1' }}
    >
      <Stack space="space.050">
        <Text size="small" appearance="subtle">
          {icon} {title}
        </Text>
        <Heading level="h2" style={{ margin: 0 }}>
          <span style={{ color: `var(--ds-text-${color === 'default' ? 'default' : color})` }}>
            {value}
          </span>
        </Heading>
        {subtitle && (
          <Text size="xsmall" appearance="subtle">
            {subtitle}
          </Text>
        )}
      </Stack>
    </Box>
  );
};

const StageBar = ({ name, duration, maxDuration, color = '#0052CC' }) => {
  const widthPercent = maxDuration > 0 ? (duration / maxDuration) * 100 : 0;
  
  return (
    <Box style={{ marginBottom: '8px' }}>
      <Stack space="space.050" alignInline="space-between">
        <Text size="small" weight="bold">
          {name}
        </Text>
        <Text size="small" appearance="subtle">
          {duration.toFixed(0)}ms
        </Text>
      </Stack>
      <Box
        backgroundColor="color.background.neutral"
        style={{
          height: '8px',
          borderRadius: '4px',
          overflow: 'hidden',
          marginTop: '4px'
        }}
      >
        <Box
          style={{
            width: `${widthPercent}%`,
            height: '100%',
            backgroundColor: color,
            transition: 'width 0.3s ease'
          }}
        />
      </Box>
    </Box>
  );
};

const AlertBanner = ({ alert }) => {
  const severityConfig = {
    high: { icon: '🔴', color: 'color.background.danger', textColor: 'color.text.danger' },
    medium: { icon: '🟡', color: 'color.background.warning', textColor: 'color.text.warning' },
    low: { icon: '🔵', color: 'color.background.information', textColor: 'color.text.information' }
  };

  const config = severityConfig[alert.severity] || severityConfig.medium;

  return (
    <Box
      padding="space.100"
      backgroundColor={config.color}
      style={{ borderRadius: '6px', marginBottom: '8px' }}
    >
      <Stack space="space.050" alignInline="start">
        <Text size="medium">{config.icon}</Text>
        <Box>
          <Text size="small" weight="bold" appearance={config.textColor}>
            {alert.type.replace(/_/g, ' ').toUpperCase()}
          </Text>
          <Text size="small" as="p" style={{ marginTop: '2px' }}>
            {alert.message}
          </Text>
        </Box>
      </Stack>
    </Box>
  );
};

const RetrievalBreakdown = ({ graphHits, vectorHits, total }) => {
  const graphPercent = total > 0 ? (graphHits / total) * 100 : 0;
  const vectorPercent = total > 0 ? (vectorHits / total) * 100 : 0;

  return (
    <Box padding="space.150" backgroundColor="color.background.neutral" style={{ borderRadius: '8px' }}>
      <Text size="small" weight="bold" style={{ marginBottom: '8px', display: 'block' }}>
        📊 Retrieval Method Effectiveness
      </Text>
      
      <Stack space="space.100">
        <Box>
          <Stack space="space.050" alignInline="space-between">
            <Text size="small">🔗 GraphRAG (Explicit)</Text>
            <Text size="small" appearance="subtle">
              {graphHits} hits ({graphPercent.toFixed(0)}%)
            </Text>
          </Stack>
          <Box
            backgroundColor="color.background.neutral"
            style={{ height: '6px', borderRadius: '3px', overflow: 'hidden', marginTop: '4px' }}
          >
            <Box
              style={{
                width: `${graphPercent}%`,
                height: '100%',
                backgroundColor: '#0052CC'
              }}
            />
          </Box>
        </Box>

        <Box>
          <Stack space="space.050" alignInline="space-between">
            <Text size="small">🧠 Vector Search (Semantic)</Text>
            <Text size="small" appearance="subtle">
              {vectorHits} hits ({vectorPercent.toFixed(0)}%)
            </Text>
          </Stack>
          <Box
            backgroundColor="color.background.neutral"
            style={{ height: '6px', borderRadius: '3px', overflow: 'hidden', marginTop: '4px' }}
          >
            <Box
              style={{
                width: `${vectorPercent}%`,
                height: '100%',
                backgroundColor: '#36B37E'
              }}
            />
          </Box>
        </Box>
      </Stack>
    </Box>
  );
};

// ==========================================
// MAIN DASHBOARD COMPONENT
// ==========================================
export const MetricsDashboard = () => {
  const [metrics, setMetrics] = useState(null);
  const [alerts, setAlerts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [selectedDate, setSelectedDate] = useState(
    new Date().toISOString().split('T')[0]
  );

  const fetchMetrics = async () => {
    try {
      setLoading(true);
      setError(null);
      
      const res = await invoke('metrics-viewer', { date: selectedDate });
      const parsed = typeof res.body === 'string' ? JSON.parse(res.body) : res.body;
      
      if (parsed.success) {
        setMetrics(parsed.metrics);
        setAlerts(parsed.alerts || []);
      } else {
        setError(parsed.error || 'Failed to load metrics');
      }
    } catch (err) {
      console.error('Metrics fetch error:', err);
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchMetrics();
  }, [selectedDate]);

  if (loading) {
    return (
      <Box padding="space.400">
        <Stack space="space.200" alignInline="center">
          <Spinner size="large" />
          <Text appearance="subtle">Loading metrics...</Text>
        </Stack>
      </Box>
    );
  }

  if (error) {
    return (
      <Box padding="space.400" backgroundColor="color.background.danger">
        <Text appearance="danger">Error: {error}</Text>
        <Button appearance="subtle" onClick={fetchMetrics} style={{ marginTop: '8px' }}>
          Retry
        </Button>
      </Box>
    );
  }

  const stageColors = {
    graph_fetch: '#0052CC',
    index_build: '#6554C0',
    hybrid_search: '#36B37E',
    vision_analysis: '#FFAB00',
    fast_llm: '#FF5630',
    rovo_summary: '#00B8D9',
    action_engine: '#172B4D',
    action_execution: '#8993A4'
  };

  const maxStageDuration = Math.max(
    ...Object.values(metrics?.stage_averages || {}),
    1
  );

  return (
    <Box padding="space.300" style={{ maxWidth: '1200px', margin: '0 auto' }}>
      <Stack space="space.300">
        
        {/* HEADER */}
        <Stack space="space.100" alignInline="space-between">
          <Box>
            <Heading level="h1">ContextShip 🧠 Metrics Dashboard</Heading>
            <Text appearance="subtle">
              AI Observability & Performance Monitoring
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
            <Button appearance="default" onClick={fetchMetrics}>
              🔄 Refresh
            </Button>
          </Stack>
        </Stack>

        <Divider />

        {/* ALERTS SECTION */}
        {alerts.length > 0 && (
          <Box>
            <Heading level="h3">⚠️ Active Alerts ({alerts.length})</Heading>
            <Box style={{ marginTop: '8px' }}>
              {alerts.map((alert, idx) => (
                <AlertBanner key={idx} alert={alert} />
              ))}
            </Box>
            <Divider />
          </Box>
        )}

        {/* KEY METRICS GRID */}
        <Box>
          <Heading level="h3">📈 Key Metrics</Heading>
          <Box
            style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))',
              gap: '12px',
              marginTop: '12px'
            }}
          >
            <MetricCard
              icon="🚀"
              title="Total Requests"
              value={metrics?.total_requests || 0}
              subtitle={`on ${selectedDate}`}
            />
            <MetricCard
              icon="⚡"
              title="Avg Latency"
              value={`${(metrics?.avg_duration_ms || 0).toFixed(0)}ms`}
              subtitle="per request"
              color={metrics?.avg_duration_ms > 5000 ? 'warning' : 'success'}
            />
            <MetricCard
              icon="❌"
              title="Error Rate"
              value={`${((metrics?.error_rate || 0) * 100).toFixed(1)}%`}
              subtitle="of requests failed"
              color={metrics?.error_rate > 0.05 ? 'danger' : 'success'}
            />
            <MetricCard
              icon="👍"
              title="Positive Feedback"
              value={`${((metrics?.feedback_positive_rate || 0) * 100).toFixed(0)}%`}
              subtitle="user satisfaction"
              color={metrics?.feedback_positive_rate > 0.7 ? 'success' : 'warning'}
            />
            <MetricCard
              icon="🤖"
              title="Actions Executed"
              value={`${((metrics?.action_execution_rate || 0) * 100).toFixed(0)}%`}
              subtitle="of decisions acted on"
            />
            <MetricCard
              icon="💰"
              title="Est. Cost"
              value={`$${(metrics?.cost_estimate_usd || 0).toFixed(2)}`}
              subtitle="today's spend"
              color="subtle"
            />
          </Box>
        </Box>

        <Divider />

        {/* STAGE LATENCY BREAKDOWN */}
        <Box>
          <Heading level="h3">⏱️ Pipeline Stage Latency</Heading>
          <Text appearance="subtle" size="small" style={{ marginBottom: '12px', display: 'block' }}>
            Average time per stage (lower is better)
          </Text>
          <Box padding="space.150" backgroundColor="color.background.neutral" style={{ borderRadius: '8px' }}>
            {metrics?.stage_averages && Object.keys(metrics.stage_averages).length > 0 ? (
              Object.entries(metrics.stage_averages).map(([stage, duration]) => (
                <StageBar
                  key={stage}
                  name={stage.replace(/_/g, ' ').toUpperCase()}
                  duration={duration}
                  maxDuration={maxStageDuration}
                  color={stageColors[stage] || '#0052CC'}
                />
              ))
            ) : (
              <Text appearance="subtle" size="small">
                No stage data available yet. Run some requests to see latency breakdown.
              </Text>
            )}
          </Box>
        </Box>

        <Divider />

        {/* RETRIEVAL QUALITY */}
        <Box>
          <Heading level="h3">🔍 Hybrid Search Quality</Heading>
          <Text appearance="subtle" size="small" style={{ marginBottom: '12px', display: 'block' }}>
            How often each retrieval method finds relevant context
          </Text>
          <RetrievalBreakdown
            graphHits={metrics?.graph_hit_count || 0}
            vectorHits={metrics?.vector_hit_count || 0}
            total={(metrics?.graph_hit_count || 0) + (metrics?.vector_hit_count || 0)}
          />
        </Box>

        <Divider />

        {/* FOOTER */}
        <Box padding="space.100" backgroundColor="color.background.neutral" style={{ borderRadius: '6px' }}>
          <Stack space="space.050" alignInline="space-between">
            <Text size="xsmall" appearance="subtle">
              Generated at: {metrics?.generated_at || 'N/A'}
            </Text>
            <Text size="xsmall" appearance="subtle">
              ContextShip v1.0 • AI Observability Powered by Forge Storage
            </Text>
          </Stack>
        </Box>

      </Stack>
    </Box>
  );
};

export default MetricsDashboard;