import React, { useEffect, useState } from 'react';
import { invoke } from '@forge/bridge';
import {
  Text, Heading, Box, Stack, Spinner, Badge, Divider, Button
} from '@forge/react';

// ==========================================
// TAB CONFIGURATION (6 tabs across 3 phases)
// ==========================================
const TABS = [
  { id: 'overview', label: '🎯 Overview', section: 'all' },
  { id: 'usage', label: '📊 Usage & Teams', section: 'usage' },
  { id: 'gaps', label: '💡 Knowledge Gaps', section: 'knowledge_gaps' },
  { id: 'trends', label: '📈 Trends', section: 'trends' },
  { id: 'roi', label: '💰 Costs & ROI', section: 'costs,roi' },
  { id: 'predictive', label: '🔮 Predictions', section: 'predictive' }
];

// ==========================================
// REUSABLE COMPONENTS
// ==========================================
const StatCard = ({ icon, label, value, subtitle, color = '#0052CC' }) => (
  <Box
    padding="space.200"
    backgroundColor="color.background.neutral"
    style={{ borderRadius: '8px', flex: 1, minWidth: '180px' }}
  >
    <Stack space="space.050">
      <Text size="small" appearance="subtle">{icon} {label}</Text>
      <Heading level="h2" style={{ margin: 0, color }}>
        {value}
      </Heading>
      {subtitle && (
        <Text size="xsmall" appearance="subtle">{subtitle}</Text>
      )}
    </Stack>
  </Box>
);

const TrendIndicator = ({ trend }) => {
  if (!trend || trend.direction === 'insufficient_data') {
    return <Badge appearance="subtle">No data</Badge>;
  }

  const config = {
    improving: { icon: '📈', label: 'Improving' },
    declining: { icon: '📉', label: 'Declining' },
    stable: { icon: '➡️', label: 'Stable' }
  };

  const c = config[trend.direction] || config.stable;

  return (
    <Stack space="space.050" alignInline="start">
      <Badge
        appearance={
          trend.direction === 'improving' ? 'added' :
          trend.direction === 'declining' ? 'removed' : 'default'
        }
      >
        {c.icon} {c.label}
      </Badge>
      <Text size="xsmall" appearance="subtle">
        {trend.change_pct > 0 ? '+' : ''}{trend.change_pct}% ({trend.strength})
      </Text>
    </Stack>
  );
};

const TeamRow = ({ team, stats, maxRequests }) => {
  const barWidth = maxRequests > 0 ? (stats.requests / maxRequests) * 100 : 0;

  return (
    <Box style={{
      display: 'flex',
      alignItems: 'center',
      padding: '10px',
      borderBottom: '1px solid #DFE1E6'
    }}>
      <Box style={{ width: '150px', fontWeight: 'bold' }}>
        <Text size="small">{team}</Text>
      </Box>

      <Box style={{ flex: 1, margin: '0 16px' }}>
        <Box style={{
          height: '8px',
          backgroundColor: '#DFE1E6',
          borderRadius: '4px',
          overflow: 'hidden'
        }}>
          <Box style={{
            width: `${barWidth}%`,
            height: '100%',
            backgroundColor: '#0052CC',
            transition: 'width 0.3s ease'
          }} />
        </Box>
      </Box>

      <Box style={{ width: '80px', textAlign: 'right' }}>
        <Text size="small" weight="bold">{stats.requests}</Text>
      </Box>

      <Box style={{ width: '80px', textAlign: 'right' }}>
        <Text size="small" appearance="subtle">{stats.unique_users} users</Text>
      </Box>

      <Box style={{ width: '100px', textAlign: 'right' }}>
        {stats.satisfaction_rate !== null ? (
          <Badge appearance={stats.satisfaction_rate > 0.7 ? 'added' : 'warning'}>
            {(stats.satisfaction_rate * 100).toFixed(0)}% 👍
          </Badge>
        ) : (
          <Text size="xsmall" appearance="subtle">No feedback</Text>
        )}
      </Box>
    </Box>
  );
};

const KnowledgeGapCard = ({ gap }) => {
  const priorityColors = {
    1: '#FF5630',
    2: '#FF8B00',
    3: '#FFAB00'
  };
  const borderColor = priorityColors[gap.rank] || '#0052CC';

  return (
    <Box
      padding="space.200"
      backgroundColor="color.background.neutral"
      style={{
        borderRadius: '8px',
        borderLeft: `4px solid ${borderColor}`,
        marginBottom: '12px'
      }}
    >
      <Stack space="space.100">
        <Stack space="space.050" alignInline="space-between">
          <Stack space="space.050" alignInline="start">
            <Badge appearance={gap.rank <= 3 ? 'removed' : 'default'}>
              #{gap.rank}
            </Badge>
            <Heading level="h4" style={{ margin: 0 }}>
              {gap.topic}
            </Heading>
          </Stack>
          <Badge appearance="added">{gap.suggested_doc_type}</Badge>
        </Stack>

        <Stack space="space.200" alignInline="start">
          <Box>
            <Text size="xsmall" appearance="subtle">Frequency</Text>
            <Text size="small" weight="bold" style={{ display: 'block' }}>
              {gap.frequency} queries
            </Text>
          </Box>
          <Box>
            <Text size="xsmall" appearance="subtle">Teams Affected</Text>
            <Text size="small" weight="bold" style={{ display: 'block' }}>
              {gap.affected_teams.length}
            </Text>
          </Box>
          <Box>
            <Text size="xsmall" appearance="subtle">Time Saved if Documented</Text>
            <Text size="small" weight="bold" style={{ display: 'block', color: '#36B37E' }}>
              {gap.estimated_time_saved}
            </Text>
          </Box>
        </Stack>

        <Box>
          <Text size="xsmall" appearance="subtle">Affected Teams:</Text>
          <Stack space="space.050" alignInline="start" style={{ marginTop: '4px', flexWrap: 'wrap' }}>
            {gap.affected_teams.map((team, idx) => (
              <Badge key={idx} appearance="default">{team}</Badge>
            ))}
          </Stack>
        </Box>

        <Box
          padding="space.100"
          backgroundColor="color.background.information"
          style={{ borderRadius: '4px' }}
        >
          <Text size="small">
            💡 <strong>Recommendation:</strong> {gap.recommendation}
          </Text>
        </Box>
      </Stack>
    </Box>
  );
};

const UsageTrendChart = ({ dailyTrend }) => {
  if (!dailyTrend || dailyTrend.length < 2) {
    return <Text appearance="subtle">Not enough data for trend chart</Text>;
  }

  const width = 600;
  const height = 180;
  const padding = 40;

  const maxRequests = Math.max(...dailyTrend.map(d => d.requests), 1);
  const xStep = (width - 2 * padding) / (dailyTrend.length - 1);
  const yScale = (height - 2 * padding) / maxRequests;

  const points = dailyTrend.map((d, i) => {
    const x = padding + i * xStep;
    const y = height - padding - d.requests * yScale;
    return `${x},${y}`;
  }).join(' ');

  return (
    <svg width={width} height={height} style={{ width: '100%', maxWidth: width }}>
      {[0, 0.25, 0.5, 0.75, 1].map(f => {
        const y = height - padding - f * (height - 2 * padding);
        return (
          <g key={f}>
            <line x1={padding} y1={y} x2={width - padding} y2={y}
                  stroke="#DFE1E6" strokeWidth="1" strokeDasharray="2,2" />
            <text x={padding - 5} y={y + 4} textAnchor="end" fontSize="10" fill="#6B778C">
              {Math.round(f * maxRequests)}
            </text>
          </g>
        );
      })}

      <polyline points={points} fill="none" stroke="#0052CC" strokeWidth="2" />

      {dailyTrend.map((d, i) => {
        const x = padding + i * xStep;
        const y = height - padding - d.requests * yScale;
        return <circle key={i} cx={x} cy={y} r="3" fill="#0052CC" />;
      })}

      {dailyTrend.map((d, i) => {
        if (i % 5 !== 0 && i !== dailyTrend.length - 1) return null;
        const x = padding + i * xStep;
        return (
          <text key={i} x={x} y={height - 10} textAnchor="middle" fontSize="10" fill="#6B778C">
            {d.date.substring(5)}
          </text>
        );
      })}
    </svg>
  );
};

const CostBreakdownChart = ({ costData }) => {
  if (!costData?.by_stage) return null;

  const stages = Object.entries(costData.by_stage)
    .sort(([, a], [, b]) => b.cost_usd - a.cost_usd);

  const maxCost = Math.max(...stages.map(([, s]) => s.cost_usd), 0.001);

  const stageColors = {
    embeddings: '#0052CC',
    vision: '#6554C0',
    fast_llm: '#00B8D9',
    action_engine: '#36B37E'
  };

  return (
    <Box padding="space.150" backgroundColor="color.background.neutral" style={{ borderRadius: '8px' }}>
      {stages.map(([stage, data]) => (
        <Box key={stage} style={{ marginBottom: '12px' }}>
          <Stack space="space.050" alignInline="space-between">
            <Text size="small" weight="bold">
              {stage.replace(/_/g, ' ').toUpperCase()}
            </Text>
            <Stack space="space.100" alignInline="end">
              <Text size="small" weight="bold">
                ${data.cost_usd.toFixed(4)}
              </Text>
              <Text size="xsmall" appearance="subtle">
                ({data.percentage}%)
              </Text>
            </Stack>
          </Stack>
          <Box style={{
            height: '8px',
            backgroundColor: '#DFE1E6',
            borderRadius: '4px',
            overflow: 'hidden',
            marginTop: '4px'
          }}>
            <Box style={{
              width: `${(data.cost_usd / maxCost) * 100}%`,
              height: '100%',
              backgroundColor: stageColors[stage] || '#0052CC',
              transition: 'width 0.3s ease'
            }} />
          </Box>
        </Box>
      ))}
    </Box>
  );
};

const ROISummaryCard = ({ roi }) => {
  if (!roi) return null;

  const { financials, executive_summary } = roi;
  const roiColor = financials.roi_percentage > 200 ? '#00FF88' :
                   financials.roi_percentage > 100 ? '#00B8D9' :
                   financials.roi_percentage > 0 ? '#FFAB00' : '#FF5630';

  return (
    <Box
      padding="space.300"
      style={{
        borderRadius: '12px',
        background: 'linear-gradient(135deg, #667eea 0%, #764ba2 100%)',
        color: 'white'
      }}
    >
      <Stack space="space.200">
        <Stack space="space.050" alignInline="space-between">
          <Heading level="h2" style={{ margin: 0, color: 'white' }}>
            💰 ROI Report
          </Heading>
          <Badge appearance="default" style={{ backgroundColor: 'rgba(255,255,255,0.2)' }}>
            {roi.period.start} to {roi.period.end}
          </Badge>
        </Stack>

        <Text size="small" style={{ color: 'rgba(255,255,255,0.9)', fontStyle: 'italic' }}>
          {executive_summary}
        </Text>

        <Box style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(140px, 1fr))',
          gap: '12px',
          marginTop: '12px'
        }}>
          <Box style={{
            padding: '12px',
            backgroundColor: 'rgba(255,255,255,0.15)',
            borderRadius: '8px'
          }}>
            <Text size="xsmall" style={{ color: 'rgba(255,255,255,0.8)' }}>ROI</Text>
            <Heading level="h2" style={{ margin: 0, color: roiColor }}>
              {financials.roi_percentage.toFixed(0)}%
            </Heading>
          </Box>

          <Box style={{
            padding: '12px',
            backgroundColor: 'rgba(255,255,255,0.15)',
            borderRadius: '8px'
          }}>
            <Text size="xsmall" style={{ color: 'rgba(255,255,255,0.8)' }}>Value Generated</Text>
            <Heading level="h3" style={{ margin: 0, color: 'white' }}>
              ${financials.total_value_generated_usd.toLocaleString()}
            </Heading>
          </Box>

          <Box style={{
            padding: '12px',
            backgroundColor: 'rgba(255,255,255,0.15)',
            borderRadius: '8px'
          }}>
            <Text size="xsmall" style={{ color: 'rgba(255,255,255,0.8)' }}>AI Costs</Text>
            <Heading level="h3" style={{ margin: 0, color: 'white' }}>
              ${financials.total_ai_cost_usd.toLocaleString()}
            </Heading>
          </Box>

          <Box style={{
            padding: '12px',
            backgroundColor: 'rgba(255,255,255,0.15)',
            borderRadius: '8px'
          }}>
            <Text size="xsmall" style={{ color: 'rgba(255,255,255,0.8)' }}>Net Benefit</Text>
            <Heading level="h3" style={{ margin: 0, color: '#00FF88' }}>
              ${financials.net_benefit_usd.toLocaleString()}
            </Heading>
          </Box>

          <Box style={{
            padding: '12px',
            backgroundColor: 'rgba(255,255,255,0.15)',
            borderRadius: '8px'
          }}>
            <Text size="xsmall" style={{ color: 'rgba(255,255,255,0.8)' }}>Payback Period</Text>
            <Heading level="h3" style={{ margin: 0, color: 'white' }}>
              {financials.payback_period_days ? `${financials.payback_period_days}d` : 'N/A'}
            </Heading>
          </Box>

          <Box style={{
            padding: '12px',
            backgroundColor: 'rgba(255,255,255,0.15)',
            borderRadius: '8px'
          }}>
            <Text size="xsmall" style={{ color: 'rgba(255,255,255,0.8)' }}>Time Saved</Text>
            <Heading level="h3" style={{ margin: 0, color: 'white' }}>
              {(roi.per_request.avg_minutes_saved * roi.financials.total_requests / 60).toFixed(1)}h
            </Heading>
          </Box>
        </Box>
      </Stack>
    </Box>
  );
};

// ==========================================
// TAB NAVIGATION
// ==========================================
const TabNavigation = ({ activeTab, onTabChange }) => (
  <Box style={{
    display: 'flex',
    gap: '4px',
    borderBottom: '2px solid #DFE1E6',
    marginBottom: '20px',
    overflowX: 'auto'
  }}>
    {TABS.map(tab => (
      <button
        key={tab.id}
        onClick={() => onTabChange(tab.id)}
        style={{
          padding: '10px 16px',
          backgroundColor: activeTab === tab.id ? '#0052CC' : 'transparent',
          color: activeTab === tab.id ? 'white' : '#172B4D',
          border: 'none',
          borderBottom: activeTab === tab.id ? '3px solid #0052CC' : '3px solid transparent',
          cursor: 'pointer',
          fontSize: '14px',
          fontWeight: activeTab === tab.id ? 'bold' : 'normal',
          borderRadius: '4px 4px 0 0',
          whiteSpace: 'nowrap',
          transition: 'all 0.2s ease'
        }}
      >
        {tab.label}
      </button>
    ))}
  </Box>
);

// ==========================================
// MAIN DASHBOARD
// ==========================================
export const AnalyticsDashboard = () => {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState(null);
  const [activeTab, setActiveTab] = useState('overview');
  const [dateRange, setDateRange] = useState({
    start: new Date(Date.now() - 30 * 24 * 60 * 60 * 1000).toISOString().split('T')[0],
    end: new Date().toISOString().split('T')[0]
  });

  const fetchData = async () => {
    try {
      setLoading(true);
      const res = await invoke('analytics-viewer', {
        startDate: dateRange.start,
        endDate: dateRange.end
      });
      const parsed = typeof res.body === 'string' ? JSON.parse(res.body) : res.body;

      if (parsed.success) {
        setData(parsed);
      } else {
        setError(parsed.error);
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const handleRefresh = async () => {
    try {
      setRefreshing(true);
      await invoke('analytics-refresh', {
        startDate: dateRange.start,
        endDate: dateRange.end
      });
      await fetchData();
    } catch (err) {
      setError(err.message);
    } finally {
      setRefreshing(false);
    }
  };

  useEffect(() => {
    fetchData();
  }, [dateRange]);

  if (loading) {
    return (
      <Box padding="space.400">
        <Stack space="space.200" alignInline="center">
          <Spinner size="large" />
          <Text appearance="subtle">Computing analytics...</Text>
        </Stack>
      </Box>
    );
  }

  const usage = data?.usage;
  const gaps = data?.knowledge_gaps || [];
  const maxTeamRequests = Math.max(
    ...Object.values(usage?.by_team || {}).map(t => t.requests),
    1
  );

  return (
    <Box padding="space.300" style={{ maxWidth: '1200px', margin: '0 auto' }}>
      <Stack space="space.300">

        {/* HEADER */}
        <Stack space="space.100" alignInline="space-between">
          <Box>
            <Heading level="h1">📊 ContextShip Analytics</Heading>
            <Text appearance="subtle">
              Usage Insights • Knowledge Gaps • Trends • ROI • Predictions
            </Text>
          </Box>
          <Stack space="space.100" alignInline="end">
            <input
              type="date"
              value={dateRange.start}
              onChange={(e) => setDateRange({ ...dateRange, start: e.target.value })}
              style={{ padding: '8px', borderRadius: '4px', border: '1px solid #DFE1E6' }}
            />
            <Text size="small">to</Text>
            <input
              type="date"
              value={dateRange.end}
              onChange={(e) => setDateRange({ ...dateRange, end: e.target.value })}
              style={{ padding: '8px', borderRadius: '4px', border: '1px solid #DFE1E6' }}
            />
            <Button appearance="subtle" onClick={handleRefresh} isDisabled={refreshing}>
              {refreshing ? <Spinner size="small" /> : '🔄 Refresh'}
            </Button>
          </Stack>
        </Stack>

        {error && (
          <Box padding="space.200" backgroundColor="color.background.danger">
            <Text appearance="danger">Error: {error}</Text>
          </Box>
        )}

        {/* TAB NAVIGATION */}
        <TabNavigation activeTab={activeTab} onTabChange={setActiveTab} />

        {/* ========================================== */}
        {/* TAB 1: OVERVIEW                             */}
        {/* ========================================== */}
        {activeTab === 'overview' && (
          <Stack space="space.300">
            {usage && (
              <Box>
                <Heading level="h3">🎯 Executive Summary</Heading>
                <Box style={{
                  display: 'flex',
                  gap: '12px',
                  flexWrap: 'wrap',
                  marginTop: '12px'
                }}>
                  <StatCard
                    icon="🚀"
                    label="Total Requests"
                    value={usage.summary.total_requests}
                    subtitle={`${usage.summary.success_rate ? (usage.summary.success_rate * 100).toFixed(0) : 0}% success rate`}
                  />
                  <StatCard
                    icon="👥"
                    label="Active Users"
                    value={usage.summary.unique_users}
                    subtitle={`across ${usage.summary.teams_engaged} teams`}
                    color="#6554C0"
                  />
                  <StatCard
                    icon="🎫"
                    label="Issues Analyzed"
                    value={usage.summary.unique_issues}
                    subtitle="unique Jira tickets"
                    color="#00B8D9"
                  />
                  <StatCard
                    icon="💡"
                    label="Knowledge Gaps"
                    value={gaps.length}
                    subtitle="documentation opportunities"
                    color="#FF5630"
                  />
                </Box>
              </Box>
            )}

            {data?.roi && (
              <ROISummaryCard roi={data.roi} />
            )}

            {usage?.daily_trend && (
              <Box>
                <Heading level="h3">📈 Daily Usage Trend</Heading>
                <Box padding="space.150" backgroundColor="color.background.neutral"
                     style={{ borderRadius: '8px', marginTop: '12px' }}>
                  <UsageTrendChart dailyTrend={usage.daily_trend} />
                </Box>
              </Box>
            )}

            {gaps.length > 0 && (
              <Box>
                <Heading level="h3">💡 Top Knowledge Gaps</Heading>
                <Text appearance="subtle" size="small" style={{ marginBottom: '12px', display: 'block' }}>
                  Most impactful documentation opportunities
                </Text>
                {gaps.slice(0, 3).map((gap, idx) => (
                  <KnowledgeGapCard key={idx} gap={gap} />
                ))}
                {gaps.length > 3 && (
                  <Button
                    appearance="subtle"
                    onClick={() => setActiveTab('gaps')}
                    style={{ marginTop: '8px' }}
                  >
                    View all {gaps.length} knowledge gaps →
                  </Button>
                )}
              </Box>
            )}
          </Stack>
        )}

        {/* ========================================== */}
        {/* TAB 2: USAGE & TEAMS                        */}
        {/* ========================================== */}
        {activeTab === 'usage' && usage && (
          <Stack space="space.300">
            <Box>
              <Heading level="h3">🏆 Team Leaderboard</Heading>
              <Text appearance="subtle" size="small" style={{ marginBottom: '12px', display: 'block' }}>
                Which teams get the most value from ContextShip?
              </Text>
              <Box padding="space.100" backgroundColor="color.background.neutral"
                   style={{ borderRadius: '8px' }}>
                <Box style={{
                  display: 'flex',
                  padding: '8px 10px',
                  borderBottom: '2px solid #DFE1E6',
                  fontWeight: 'bold'
                }}>
                  <Box style={{ width: '150px' }}><Text size="xsmall">Team</Text></Box>
                  <Box style={{ flex: 1, margin: '0 16px' }}><Text size="xsmall">Requests</Text></Box>
                  <Box style={{ width: '80px', textAlign: 'right' }}><Text size="xsmall">Count</Text></Box>
                  <Box style={{ width: '80px', textAlign: 'right' }}><Text size="xsmall">Users</Text></Box>
                  <Box style={{ width: '100px', textAlign: 'right' }}><Text size="xsmall">Satisfaction</Text></Box>
                </Box>

                {Object.entries(usage.by_team)
                  .sort(([, a], [, b]) => b.requests - a.requests)
                  .map(([team, stats]) => (
                    <TeamRow
                      key={team}
                      team={team}
                      stats={stats}
                      maxRequests={maxTeamRequests}
                    />
                  ))}
              </Box>
            </Box>

            {usage?.by_feature && (
              <Box>
                <Heading level="h3">🎨 Feature Adoption</Heading>
                <Box style={{
                  display: 'grid',
                  gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))',
                  gap: '12px',
                  marginTop: '12px'
                }}>
                  <Box padding="space.150" backgroundColor="color.background.neutral" style={{ borderRadius: '8px' }}>
                    <Text size="small" appearance="subtle">🖼️ Vision Analysis</Text>
                    <Heading level="h3" style={{ margin: '4px 0' }}>
                      {(usage.by_feature.vision_analysis.adoption_rate * 100).toFixed(0)}%
                    </Heading>
                    <Text size="xsmall" appearance="subtle">
                      {usage.by_feature.vision_analysis.usage_count} requests with diagrams
                    </Text>
                  </Box>

                  <Box padding="space.150" backgroundColor="color.background.neutral" style={{ borderRadius: '8px' }}>
                    <Text size="small" appearance="subtle">🤖 Automated Actions</Text>
                    <Heading level="h3" style={{ margin: '4px 0' }}>
                      {(usage.by_feature.automated_actions.execution_rate * 100).toFixed(0)}%
                    </Heading>
                    <Text size="xsmall" appearance="subtle">
                      {usage.by_feature.automated_actions.executed} of {usage.by_feature.automated_actions.decided} executed
                    </Text>
                  </Box>

                  <Box padding="space.150" backgroundColor="color.background.neutral" style={{ borderRadius: '8px' }}>
                    <Text size="small" appearance="subtle">💬 Feedback Loop</Text>
                    <Heading level="h3" style={{ margin: '4px 0' }}>
                      {(usage.by_feature.feedback_loop.feedback_rate * 100).toFixed(0)}%
                    </Heading>
                    <Text size="xsmall" appearance="subtle">
                      {(usage.by_feature.feedback_loop.positive_rate * 100).toFixed(0)}% positive
                    </Text>
                  </Box>

                  <Box padding="space.150" backgroundColor="color.background.neutral" style={{ borderRadius: '8px' }}>
                    <Text size="small" appearance="subtle">🔒 PII Detection</Text>
                    <Heading level="h3" style={{ margin: '4px 0' }}>
                      {(usage.by_feature.pii_detection.detection_rate * 100).toFixed(0)}%
                    </Heading>
                    <Text size="xsmall" appearance="subtle">
                      {usage.by_feature.pii_detection.events_count} events detected
                    </Text>
                  </Box>
                </Box>
              </Box>
            )}

            {usage?.top_issues && usage.top_issues.length > 0 && (
              <Box>
                <Heading level="h3">🎫 Most Requested Issues</Heading>
                <Box padding="space.100" backgroundColor="color.background.neutral" style={{ borderRadius: '8px' }}>
                  {usage.top_issues.map((issue, idx) => (
                    <Box key={idx} style={{
                      display: 'flex',
                      justifyContent: 'space-between',
                      padding: '8px',
                      borderBottom: '1px solid #DFE1E6'
                    }}>
                      <Text size="small" weight="bold">{issue.issue_key}</Text>
                      <Badge appearance="default">{issue.request_count} requests</Badge>
                    </Box>
                  ))}
                </Box>
              </Box>
            )}
          </Stack>
        )}

        {/* ========================================== */}
        {/* TAB 3: KNOWLEDGE GAPS                       */}
        {/* ========================================== */}
        {activeTab === 'gaps' && (
          <Stack space="space.200">
            <Heading level="h3">💡 Knowledge Gap Registry</Heading>
            <Text appearance="subtle" size="small" style={{ marginBottom: '12px', display: 'block' }}>
              Topics that need documentation — sorted by impact.
            </Text>

            {gaps.length > 0 ? (
              gaps.map((gap, idx) => (
                <KnowledgeGapCard key={idx} gap={gap} />
              ))
            ) : (
              <Box padding="space.300" backgroundColor="color.background.success" style={{ borderRadius: '8px' }}>
                <Stack space="space.050" alignInline="start">
                  <Text size="large">🎉</Text>
                  <Text weight="bold">No significant knowledge gaps detected!</Text>
                  <Text size="small" appearance="subtle">
                    Your team's documentation coverage appears to be strong.
                  </Text>
                </Stack>
              </Box>
            )}
          </Stack>
        )}

        {/* ========================================== */}
        {/* TAB 4: TRENDS                               */}
        {/* ========================================== */}
        {activeTab === 'trends' && (
          <Stack space="space.300">
            {data?.quality_trends && (
              <Box>
                <Heading level="h3">📈 Quality Trends</Heading>
                <Box style={{
                  display: 'grid',
                  gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))',
                  gap: '12px',
                  marginTop: '12px'
                }}>
                  <Box padding="space.150" backgroundColor="color.background.neutral" style={{ borderRadius: '8px' }}>
                    <Text size="small" appearance="subtle">User Satisfaction</Text>
                    <TrendIndicator trend={data.quality_trends.trends.satisfaction} />
                    {data.quality_trends.percentiles?.satisfaction && (
                      <Box style={{ marginTop: '8px' }}>
                        <Text size="xsmall" appearance="subtle">
                          P50: {(data.quality_trends.percentiles.satisfaction.p50 * 100).toFixed(0)}% |
                          P95: {(data.quality_trends.percentiles.satisfaction.p95 * 100).toFixed(0)}%
                        </Text>
                      </Box>
                    )}
                  </Box>

                  <Box padding="space.150" backgroundColor="color.background.neutral" style={{ borderRadius: '8px' }}>
                    <Text size="small" appearance="subtle">Action Success Rate</Text>
                    <TrendIndicator trend={data.quality_trends.trends.action_success} />
                  </Box>

                  <Box padding="space.150" backgroundColor="color.background.neutral" style={{ borderRadius: '8px' }}>
                    <Text size="small" appearance="subtle">Request Volume</Text>
                    <TrendIndicator trend={data.quality_trends.trends.request_volume} />
                  </Box>

                  <Box padding="space.150" backgroundColor="color.background.neutral" style={{ borderRadius: '8px' }}>
                    <Text size="small" appearance="subtle">Retrieval Quality</Text>
                    <TrendIndicator trend={data.retrieval_trends?.trends.retrieval_quality} />
                  </Box>
                </Box>
              </Box>
            )}

            {data?.retrieval_trends?.series && (
              <Box>
                <Heading level="h3">🔍 Retrieval Method Effectiveness</Heading>
                <Text appearance="subtle" size="small" style={{ marginBottom: '12px', display: 'block' }}>
                  GraphRAG vs Vector Search — last 7 days
                </Text>
                <Box padding="space.150" backgroundColor="color.background.neutral" style={{ borderRadius: '8px' }}>
                  {data.retrieval_trends.series.dates?.slice(-7).map((date, idx) => {
                    const graphRate = data.retrieval_trends.series.graph_hit_rates?.slice(-7)[idx];
                    const vectorRate = data.retrieval_trends.series.vector_hit_rates?.slice(-7)[idx];
                    if (graphRate === null || graphRate === undefined) return null;

                    return (
                      <Box key={date} style={{ marginBottom: '8px' }}>
                        <Text size="xsmall" appearance="subtle">{date}</Text>
                        <Box style={{ display: 'flex', gap: '8px', marginTop: '4px' }}>
                          <Box style={{ flex: 1 }}>
                            <Box style={{
                              height: '6px',
                              backgroundColor: '#DFE1E6',
                              borderRadius: '3px',
                              overflow: 'hidden'
                            }}>
                              <Box style={{
                                width: `${graphRate * 100}%`,
                                height: '100%',
                                backgroundColor: '#0052CC'
                              }} />
                            </Box>
                            <Text size="xsmall">GraphRAG: {(graphRate * 100).toFixed(0)}%</Text>
                          </Box>
                          <Box style={{ flex: 1 }}>
                            <Box style={{
                              height: '6px',
                              backgroundColor: '#DFE1E6',
                              borderRadius: '3px',
                              overflow: 'hidden'
                            }}>
                              <Box style={{
                                width: `${vectorRate * 100}%`,
                                height: '100%',
                                backgroundColor: '#36B37E'
                              }} />
                            </Box>
                            <Text size="xsmall">Vector: {(vectorRate * 100).toFixed(0)}%</Text>
                          </Box>
                        </Box>
                      </Box>
                    );
                  })}
                </Box>
              </Box>
            )}
          </Stack>
        )}

        {/* ========================================== */}
        {/* TAB 5: COSTS & ROI                          */}
        {/* ========================================== */}
        {activeTab === 'roi' && (
          <Stack space="space.300">
            {data?.roi && (
              <ROISummaryCard roi={data.roi} />
            )}

            {data?.costs && (
              <Box>
                <Heading level="h3">💵 Cost Analytics</Heading>
                <Box style={{
                  display: 'grid',
                  gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))',
                  gap: '12px',
                  marginTop: '12px'
                }}>
                  <StatCard
                    icon="💰"
                    label="Total AI Cost"
                    value={`$${data.costs.summary.total_cost_usd.toFixed(2)}`}
                    subtitle={`avg $${data.costs.summary.avg_cost_per_request.toFixed(4)}/request`}
                    color="#FF5630"
                  />
                  <StatCard
                    icon="📊"
                    label="Daily Average"
                    value={`$${data.costs.summary.avg_daily_cost_usd.toFixed(2)}`}
                    subtitle="per day"
                  />
                  <StatCard
                    icon="🔮"
                    label="30-Day Forecast"
                    value={`$${data.costs.projections.next_30_days_usd.toFixed(2)}`}
                    subtitle="projected spend"
                    color="#6554C0"
                  />
                </Box>

                <Box style={{ marginTop: '16px' }}>
                  <Text weight="bold" size="small" style={{ marginBottom: '8px', display: 'block' }}>
                    Cost Breakdown by Stage:
                  </Text>
                  <CostBreakdownChart costData={data.costs} />
                </Box>
              </Box>
            )}

            {data?.roi?.by_team && Object.keys(data.roi.by_team).length > 0 && (
              <Box>
                <Heading level="h3">👥 ROI by Team</Heading>
                <Box padding="space.100" backgroundColor="color.background.neutral" style={{ borderRadius: '8px' }}>
                  {Object.entries(data.roi.by_team)
                    .sort(([, a], [, b]) => b.value_usd - a.value_usd)
                    .map(([team, stats]) => {
                      const teamROI = stats.cost_usd > 0
                        ? ((stats.value_usd - stats.cost_usd) / stats.cost_usd * 100)
                        : 0;

                      return (
                        <Box key={team} style={{
                          padding: '12px',
                          borderBottom: '1px solid #DFE1E6'
                        }}>
                          <Stack space="space.050" alignInline="space-between">
                            <Text size="small" weight="bold">{team}</Text>
                            <Badge appearance={teamROI > 100 ? 'added' : teamROI > 0 ? 'warning' : 'removed'}>
                              ROI: {teamROI.toFixed(0)}%
                            </Badge>
                          </Stack>
                          <Stack space="space.200" style={{ marginTop: '8px' }}>
                            <Box>
                              <Text size="xsmall" appearance="subtle">Value Generated</Text>
                              <Text size="small" weight="bold" style={{ color: '#36B37E', display: 'block' }}>
                                ${stats.value_usd.toFixed(2)}
                              </Text>
                            </Box>
                            <Box>
                              <Text size="xsmall" appearance="subtle">AI Cost</Text>
                              <Text size="small" weight="bold" style={{ color: '#FF5630', display: 'block' }}>
                                ${stats.cost_usd.toFixed(2)}
                              </Text>
                            </Box>
                            <Box>
                              <Text size="xsmall" appearance="subtle">Time Saved</Text>
                              <Text size="small" weight="bold" style={{ display: 'block' }}>
                                {(stats.minutes_saved / 60).toFixed(1)} hours
                              </Text>
                            </Box>
                          </Stack>
                        </Box>
                      );
                    })}
                </Box>
              </Box>
            )}

            {data?.roi?.per_request && (
              <Box padding="space.200" backgroundColor="color.background.neutral" style={{ borderRadius: '8px' }}>
                <Heading level="h4">📐 Per-Request Economics</Heading>
                <Stack space="space.100" alignInline="start">
                  <Text size="small">
                    💎 <strong>Avg Value per Request:</strong> ${data.roi.per_request.avg_value_usd.toFixed(4)}
                  </Text>
                  <Text size="small">
                    💸 <strong>Avg Cost per Request:</strong> ${data.roi.per_request.avg_cost_usd.toFixed(4)}
                  </Text>
                  <Text size="small">
                    📈 <strong>Avg Net per Request:</strong> ${data.roi.per_request.avg_net_usd.toFixed(4)}
                  </Text>
                  <Text size="small">
                    ⏱️ <strong>Avg Minutes Saved:</strong> {data.roi.per_request.avg_minutes_saved.toFixed(1)} min
                  </Text>
                </Stack>
              </Box>
            )}
          </Stack>
        )}

        {/* ========================================== */}
        {/* TAB 6: PREDICTIVE INSIGHTS (Phase 3)        */}
        {/* ========================================== */}
        {activeTab === 'predictive' && data?.predictive && (
          <Stack space="space.300">
            {/* Executive Summary */}
            <Box
              padding="space.300"
              style={{
                borderRadius: '12px',
                background: 'linear-gradient(135deg, #f093fb 0%, #f5576c 100%)',
                color: 'white'
              }}
            >
              <Stack space="space.200">
                <Heading level="h2" style={{ margin: 0, color: 'white' }}>
                  🔮 Predictive Insights
                </Heading>
                <Text size="small" style={{ color: 'rgba(255,255,255,0.95)' }}>
                  {data.predictive.executive_summary}
                </Text>
                <Box style={{
                  display: 'flex',
                  gap: '12px',
                  marginTop: '12px',
                  flexWrap: 'wrap'
                }}>
                  <Box style={{
                    padding: '10px 16px',
                    backgroundColor: 'rgba(255,255,255,0.2)',
                    borderRadius: '6px'
                  }}>
                    <Text size="xsmall" style={{ color: 'rgba(255,255,255,0.8)' }}>System Health</Text>
                    <Text weight="bold" style={{ color: 'white', display: 'block' }}>
                      {data.predictive.quality_risks?.overall_health === 'healthy' ? '✅ Healthy' :
                       data.predictive.quality_risks?.overall_health === 'degraded' ? '⚠️ Degraded' :
                       '🚨 At Risk'}
                    </Text>
                  </Box>
                  <Box style={{
                    padding: '10px 16px',
                    backgroundColor: 'rgba(255,255,255,0.2)',
                    borderRadius: '6px'
                  }}>
                    <Text size="xsmall" style={{ color: 'rgba(255,255,255,0.8)' }}>Critical Gaps</Text>
                    <Text weight="bold" style={{ color: 'white', display: 'block' }}>
                      {data.predictive.knowledge_gap_predictions?.summary?.critical_count || 0}
                    </Text>
                  </Box>
                  <Box style={{
                    padding: '10px 16px',
                    backgroundColor: 'rgba(255,255,255,0.2)',
                    borderRadius: '6px'
                  }}>
                    <Text size="xsmall" style={{ color: 'rgba(255,255,255,0.8)' }}>30-Day Forecast</Text>
                    <Text weight="bold" style={{ color: 'white', display: 'block' }}>
                      {data.predictive.demand_forecast?.overall?.totals?.next_30_days?.toFixed(0) || 0} requests
                    </Text>
                  </Box>
                </Box>
              </Stack>
            </Box>

            {/* Demand Forecast */}
            {data.predictive.demand_forecast && (
              <Box>
                <Heading level="h3">📊 Demand Forecast</Heading>
                <Box style={{
                  display: 'grid',
                  gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))',
                  gap: '12px',
                  marginTop: '12px'
                }}>
                  <StatCard
                    icon="📅"
                    label="Next 7 Days"
                    value={data.predictive.demand_forecast.overall.totals.next_7_days}
                    subtitle="requests"
                  />
                  <StatCard
                    icon="📆"
                    label="Next 30 Days"
                    value={data.predictive.demand_forecast.overall.totals.next_30_days}
                    subtitle="requests"
                    color="#6554C0"
                  />
                  <StatCard
                    icon="📈"
                    label="Next 90 Days"
                    value={data.predictive.demand_forecast.overall.totals.next_90_days}
                    subtitle="requests"
                    color="#00B8D9"
                  />
                  <StatCard
                    icon="⚡"
                    label="Peak Day"
                    value={data.predictive.demand_forecast.overall.peak_prediction.volume}
                    subtitle={data.predictive.demand_forecast.overall.peak_prediction.date}
                    color="#FF5630"
                  />
                </Box>

                {data.predictive.demand_forecast.capacity_recommendations?.length > 0 && (
                  <Box padding="space.150" backgroundColor="color.background.information"
                       style={{ borderRadius: '8px', marginTop: '12px' }}>
                    <Text weight="bold" size="small">💡 Capacity Recommendations:</Text>
                    {data.predictive.demand_forecast.capacity_recommendations.map((rec, idx) => (
                      <Box key={idx} style={{ marginTop: '8px', paddingLeft: '16px' }}>
                        <Badge appearance={rec.priority === 'high' ? 'removed' : 'default'}>
                          {rec.priority}
                        </Badge>
                        <Text size="small" style={{ marginLeft: '8px' }}>{rec.message}</Text>
                      </Box>
                    ))}
                  </Box>
                )}
              </Box>
            )}

            {/* Cost Projections */}
            {data.predictive.cost_projections && (
              <Box>
                <Heading level="h3">💵 Cost Projections</Heading>
                <Box style={{
                  display: 'grid',
                  gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))',
                  gap: '12px',
                  marginTop: '12px'
                }}>
                  <StatCard
                    icon="💰"
                    label="Next 30 Days"
                    value={`$${data.predictive.cost_projections.forecast.next_30_days_usd.toFixed(2)}`}
                    subtitle="projected spend"
                    color="#FF5630"
                  />
                  <StatCard
                    icon="💼"
                    label="Suggested Budget"
                    value={`$${data.predictive.cost_projections.budget_recommendations.suggested_monthly_budget_usd.toFixed(2)}`}
                    subtitle="with 20% buffer"
                    color="#6554C0"
                  />
                  <StatCard
                    icon="🚨"
                    label="Alert Threshold"
                    value={`$${data.predictive.cost_projections.budget_recommendations.alert_threshold_usd.toFixed(2)}`}
                    subtitle="notify if exceeded"
                    color="#FF8B00"
                  />
                </Box>

                {data.predictive.cost_projections.cost_optimization_opportunities?.length > 0 && (
                  <Box padding="space.150" backgroundColor="color.background.neutral"
                       style={{ borderRadius: '8px', marginTop: '12px' }}>
                    <Text weight="bold" size="small">🔧 Cost Optimization Opportunities:</Text>
                    {data.predictive.cost_projections.cost_optimization_opportunities.map((opp, idx) => (
                      <Box key={idx} style={{ marginTop: '8px', paddingLeft: '16px' }}>
                        <Badge appearance={opp.priority === 'high' ? 'warning' : 'default'}>
                          {opp.priority}
                        </Badge>
                        <Text size="small" style={{ marginLeft: '8px' }}>{opp.message}</Text>
                      </Box>
                    ))}
                  </Box>
                )}
              </Box>
            )}

            {/* Knowledge Gap Predictions */}
            {data.predictive.knowledge_gap_predictions?.predictions?.length > 0 && (
              <Box>
                <Heading level="h3">💡 Knowledge Gap Growth Predictions</Heading>
                <Text appearance="subtle" size="small" style={{ marginBottom: '12px', display: 'block' }}>
                  Which gaps will grow most urgently? Prioritize documentation accordingly.
                </Text>

                {data.predictive.knowledge_gap_predictions.predictions.slice(0, 5).map((pred, idx) => {
                  const urgencyColors = {
                    critical: '#FF5630',
                    high: '#FF8B00',
                    medium: '#FFAB00',
                    low: '#36B37E'
                  };

                  return (
                    <Box
                      key={idx}
                      padding="space.150"
                      backgroundColor="color.background.neutral"
                      style={{
                        borderRadius: '8px',
                        marginBottom: '8px',
                        borderLeft: `4px solid ${urgencyColors[pred.urgency]}`
                      }}
                    >
                      <Stack space="space.050" alignInline="space-between">
                        <Stack space="space.050" alignInline="start">
                          <Badge appearance={pred.urgency === 'critical' ? 'removed' :
                                             pred.urgency === 'high' ? 'warning' : 'default'}>
                            {pred.urgency.toUpperCase()}
                          </Badge>
                          <Text weight="bold" size="small">{pred.topic}</Text>
                        </Stack>
                        <Badge appearance="added">{pred.suggested_doc_type}</Badge>
                      </Stack>

                      <Stack space="space.200" style={{ marginTop: '8px' }}>
                        <Box>
                          <Text size="xsmall" appearance="subtle">Current Frequency</Text>
                          <Text size="small" weight="bold" style={{ display: 'block' }}>
                            {pred.current_frequency} queries
                          </Text>
                        </Box>
                        <Box>
                          <Text size="xsmall" appearance="subtle">Predicted Next 30 Days</Text>
                          <Text size="small" weight="bold" style={{ display: 'block', color: '#FF5630' }}>
                            {pred.predicted_30_day_frequency} queries
                          </Text>
                        </Box>
                        <Box>
                          <Text size="xsmall" appearance="subtle">Monthly Time Cost</Text>
                          <Text size="small" weight="bold" style={{ display: 'block', color: '#6554C0' }}>
                            {pred.estimated_monthly_time_cost_hours} hours
                          </Text>
                        </Box>
                      </Stack>
                    </Box>
                  );
                })}
              </Box>
            )}

            {/* Quality Risks */}
            {data.predictive.quality_risks?.risks?.length > 0 && (
              <Box>
                <Heading level="h3">⚠️ Quality Risk Predictions</Heading>
                <Box padding="space.150" backgroundColor="color.background.neutral" style={{ borderRadius: '8px' }}>
                  {data.predictive.quality_risks.risks.map((risk, idx) => (
                    <Box key={idx} style={{
                      padding: '10px',
                      marginBottom: idx < data.predictive.quality_risks.risks.length - 1 ? '8px' : 0,
                      backgroundColor: risk.severity === 'high' ? 'color.background.danger' :
                                       risk.severity === 'medium' ? 'color.background.warning' :
                                       'color.background.information',
                      borderRadius: '6px'
                    }}>
                      <Stack space="space.050" alignInline="start">
                        <Stack space="space.050" alignInline="start">
                          <Badge appearance={risk.severity === 'high' ? 'removed' :
                                             risk.severity === 'medium' ? 'warning' : 'default'}>
                            {risk.severity}
                          </Badge>
                          <Text size="small" weight="bold">{risk.risk_type.replace(/_/g, ' ')}</Text>
                        </Stack>
                        <Text size="small">{risk.message}</Text>
                        {risk.recommended_action && (
                          <Text size="xsmall" appearance="subtle">
                            💡 <strong>Action:</strong> {risk.recommended_action}
                          </Text>
                        )}
                      </Stack>
                    </Box>
                  ))}
                </Box>
              </Box>
            )}

            {/* Strategic Recommendations */}
            {data.predictive.strategic_recommendations?.length > 0 && (
              <Box>
                <Heading level="h3">🎯 Strategic Recommendations</Heading>
                <Box padding="space.150" backgroundColor="color.background.neutral" style={{ borderRadius: '8px' }}>
                  {data.predictive.strategic_recommendations.slice(0, 8).map((rec, idx) => (
                    <Box key={idx} style={{
                      padding: '10px',
                      marginBottom: idx < 7 ? '8px' : 0,
                      borderBottom: idx < 7 ? '1px solid #DFE1E6' : 'none'
                    }}>
                      <Stack space="space.050" alignInline="start">
                        <Stack space="space.050" alignInline="start">
                          <Badge appearance={rec.priority === 'immediate' || rec.priority === 'high' ? 'removed' :
                                             rec.priority === 'medium' ? 'warning' : 'default'}>
                            {rec.priority}
                          </Badge>
                          {rec.category && (
                            <Badge appearance="subtle">{rec.category}</Badge>
                          )}
                        </Stack>
                        <Text size="small">{rec.message}</Text>
                        {rec.action && (
                          <Text size="xsmall" appearance="subtle">
                            → {rec.action}
                          </Text>
                        )}
                      </Stack>
                    </Box>
                  ))}
                </Box>
              </Box>
            )}
          </Stack>
        )}

        {/* FOOTER */}
        <Box padding="space.100" backgroundColor="color.background.neutral" style={{ borderRadius: '6px' }}>
          <Stack space="space.050" alignInline="space-between">
            <Text size="xsmall" appearance="subtle">
              Period: {data?.period?.start} to {data?.period?.end}
            </Text>
            <Text size="xsmall" appearance="subtle">
              Generated: {usage?.generated_at ? new Date(usage.generated_at).toLocaleString() : 'N/A'}
            </Text>
          </Stack>
        </Box>

      </Stack>
    </Box>
  );
};

export default AnalyticsDashboard;