import React, { useEffect, useState } from 'react';
import { invoke } from '@forge/bridge';
import {
  Text, Heading, Box, Stack, Spinner, Badge, Divider, Button, Select
} from '@forge/react';

// ==========================================
// SCORE VISUALIZATION COMPONENT
// ==========================================
const ScoreCircle = ({ score, size = 80, label }) => {
  const getColor = (score) => {
    if (score >= 0.85) return '#36B37E';  // Green
    if (score >= 0.70) return '#FFAB00';  // Yellow
    if (score >= 0.50) return '#FF8B00';  // Orange
    return '#FF5630';                      // Red
  };
  
  const color = getColor(score);
  const circumference = 2 * Math.PI * 35;
  const strokeDashoffset = circumference - (score * circumference);
  
  return (
    <Box style={{ textAlign: 'center' }}>
      <svg width={size} height={size} style={{ transform: 'rotate(-90deg)' }}>
        <circle
          cx={size/2} cy={size/2} r="35"
          stroke="#DFE1E6" strokeWidth="6" fill="none"
        />
        <circle
          cx={size/2} cy={size/2} r="35"
          stroke={color} strokeWidth="6" fill="none"
          strokeDasharray={circumference}
          strokeDashoffset={strokeDashoffset}
          strokeLinecap="round"
          style={{ transition: 'stroke-dashoffset 0.5s ease' }}
        />
      </svg>
      <Text weight="bold" style={{ 
        position: 'absolute', 
        top: size/2 - 10, 
        left: 0, 
        right: 0, 
        textAlign: 'center',
        fontSize: '18px',
        color
      }}>
        {(score * 100).toFixed(0)}%
      </Text>
      {label && (
        <Text size="small" appearance="subtle" style={{ display: 'block', marginTop: '4px' }}>
          {label}
        </Text>
      )}
    </Box>
  );
};

// ==========================================
// TEST RESULT ROW
// ==========================================
const TestResultRow = ({ result }) => {
  const statusColor = result.status === 'completed' ? 'added' : 'removed';
  const compositeColor = result.composite_score >= 0.85 ? 'success' : 
                          result.composite_score >= 0.70 ? 'warning' : 'danger';
  
  return (
    <Box 
      padding="space.150" 
      backgroundColor="color.background.neutral"
      style={{ borderRadius: '6px', marginBottom: '8px' }}
    >
      <Stack space="space.100" alignInline="space-between">
        <Box style={{ flex: 1 }}>
          <Stack space="space.050" alignInline="start">
            <Stack space="space.050" alignInline="start">
              <Badge appearance={statusColor}>
                {result.status === 'completed' ? '✓' : '✗'}
              </Badge>
              <Text weight="bold" size="small">{result.test_name}</Text>
              <Badge appearance="subtle">{result.category}</Badge>
              <Badge appearance="subtle">{result.difficulty}</Badge>
            </Stack>
            
            <Stack space="space.200" style={{ marginTop: '8px' }}>
              <Box>
                <Text size="xsmall" appearance="subtle">Retrieval F1</Text>
                <Text size="small" weight="bold">
                  {(result.retrieval?.f1_score * 100 || 0).toFixed(0)}%
                </Text>
              </Box>
              <Box>
                <Text size="xsmall" appearance="subtle">Summary Quality</Text>
                <Text size="small" weight="bold">
                  {(result.summary?.overall_score * 100 || 0).toFixed(0)}%
                </Text>
              </Box>
              <Box>
                <Text size="xsmall" appearance="subtle">Action Correct</Text>
                <Text size="small" weight="bold">
                  {result.action?.correct_action ? '✓' : '✗'}
                </Text>
              </Box>
            </Stack>
          </Stack>
        </Box>
        
        <Box style={{ textAlign: 'center', minWidth: '100px' }}>
          <Text size="xsmall" appearance="subtle">Composite</Text>
          <Heading level="h2" style={{ 
            margin: 0,
            color: compositeColor === 'success' ? '#36B37E' : 
                   compositeColor === 'warning' ? '#FFAB00' : '#FF5630'
          }}>
            {(result.composite_score * 100 || 0).toFixed(0)}%
          </Heading>
        </Box>
      </Stack>
    </Box>
  );
};

// ==========================================
// TREND CHART (Simple SVG)
// ==========================================
const TrendChart = ({ runs, metric = 'composite_avg' }) => {
  if (!runs || runs.length < 2) {
    return (
      <Text appearance="subtle" size="small">
        Need at least 2 runs to show trends
      </Text>
    );
  }
  
  const width = 600;
  const height = 200;
  const padding = 40;
  
  const values = runs.map(r => r.aggregate_scores?.[metric] || 0);
  const maxValue = Math.max(...values, 1);
  const minValue = Math.min(...values, 0);
  
  const xStep = (width - 2 * padding) / (runs.length - 1);
  const yScale = (height - 2 * padding) / (maxValue - minValue || 1);
  
  const points = values.map((v, i) => {
    const x = padding + i * xStep;
    const y = height - padding - (v - minValue) * yScale;
    return `${x},${y}`;
  }).join(' ');
  
  return (
    <svg width={width} height={height} style={{ width: '100%', maxWidth: width }}>
      {/* Grid lines */}
      {[0, 0.25, 0.5, 0.75, 1].map(fraction => {
        const y = height - padding - fraction * (height - 2 * padding);
        return (
          <g key={fraction}>
            <line x1={padding} y1={y} x2={width - padding} y2={y} 
                  stroke="#DFE1E6" strokeWidth="1" strokeDasharray="2,2" />
            <text x={padding - 5} y={y + 4} textAnchor="end" 
                  fontSize="10" fill="#6B778C">
              {(minValue + fraction * (maxValue - minValue)).toFixed(2)}
            </text>
          </g>
        );
      })}
      
      {/* Line */}
      <polyline
        points={points}
        fill="none"
        stroke="#0052CC"
        strokeWidth="2"
      />
      
      {/* Points */}
      {values.map((v, i) => {
        const x = padding + i * xStep;
        const y = height - padding - (v - minValue) * yScale;
        return (
          <circle key={i} cx={x} cy={y} r="4" fill="#0052CC" />
        );
      })}
    </svg>
  );
};

// ==========================================
// MAIN EVAL DASHBOARD
// ==========================================
export const EvalDashboard = () => {
  const [runs, setRuns] = useState([]);
  const [latestRun, setLatestRun] = useState(null);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState(null);
  
  const fetchHistory = async () => {
    try {
      setLoading(true);
      const res = await invoke('eval-history', { limit: 10 });
      const parsed = typeof res.body === 'string' ? JSON.parse(res.body) : res.body;
      
      if (parsed.success) {
        setRuns(parsed.runs || []);
        setLatestRun(parsed.runs?.[0] || null);
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };
  
  const runEvaluation = async () => {
    try {
      setRunning(true);
      setError(null);
      
      const res = await invoke('eval-runner', {});
      const parsed = typeof res.body === 'string' ? JSON.parse(res.body) : res.body;
      
      if (parsed.success) {
        setLatestRun(parsed.results);
        await fetchHistory();
      } else {
        setError(parsed.error || 'Evaluation failed');
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setRunning(false);
    }
  };
  
  useEffect(() => {
    fetchHistory();
  }, []);
  
  if (loading) {
    return (
      <Box padding="space.400">
        <Stack space="space.200" alignInline="center">
          <Spinner size="large" />
          <Text appearance="subtle">Loading evaluation data...</Text>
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
            <Heading level="h1">🎯 ContextShip Evaluation Dashboard</Heading>
            <Text appearance="subtle">
              Automated Quality Assurance & Regression Detection
            </Text>
          </Box>
          <Button 
            appearance="primary" 
            onClick={runEvaluation}
            isDisabled={running}
          >
            {running ? (
              <><Spinner size="small" /> Running...</>
            ) : (
              '▶ Run Evaluation Suite'
            )}
          </Button>
        </Stack>
        
        {error && (
          <Box padding="space.200" backgroundColor="color.background.danger">
            <Text appearance="danger">Error: {error}</Text>
          </Box>
        )}
        
        <Divider />
        
        {/* LATEST RUN SUMMARY */}
        {latestRun && (
          <Box>
            <Heading level="h3">Latest Run: {latestRun.run_id}</Heading>
            <Text appearance="subtle" size="small" style={{ marginBottom: '16px', display: 'block' }}>
              {latestRun.completed_at} • {latestRun.completed_tests}/{latestRun.total_tests} tests passed
            </Text>
            
            <Stack space="space.300" alignInline="center" style={{ 
              display: 'flex', 
              flexWrap: 'wrap',
              justifyContent: 'space-around',
              padding: '20px',
              backgroundColor: 'color.background.neutral',
              borderRadius: '8px'
            }}>
              <ScoreCircle 
                score={latestRun.aggregate_scores?.composite_avg || 0} 
                label="Composite" 
              />
              <ScoreCircle 
                score={latestRun.aggregate_scores?.retrieval_f1_avg || 0} 
                label="Retrieval F1" 
              />
              <ScoreCircle 
                score={latestRun.aggregate_scores?.summary_quality_avg || 0} 
                label="Summary Quality" 
              />
            </Stack>
            
            {/* Category Breakdown */}
            {latestRun.by_category && (
              <Box padding="space.150" style={{ marginTop: '16px' }}>
                <Text weight="bold" size="small" style={{ marginBottom: '8px', display: 'block' }}>
                  Performance by Category:
                </Text>
                <Stack space="space.100">
                  {Object.entries(latestRun.by_category).map(([cat, score]) => (
                    <Box key={cat} style={{ 
                      display: 'flex', 
                      justifyContent: 'space-between',
                      padding: '8px',
                      backgroundColor: 'color.background.neutral',
                      borderRadius: '4px'
                    }}>
                      <Text size="small">{cat}</Text>
                      <Badge appearance={score >= 0.85 ? 'added' : score >= 0.70 ? 'warning' : 'removed'}>
                        {(score * 100).toFixed(0)}%
                      </Badge>
                    </Box>
                  ))}
                </Stack>
              </Box>
            )}
            
            {/* Regression Alerts */}
            {latestRun.regression_alerts?.length > 0 && (
              <Box padding="space.150" backgroundColor="color.background.danger" 
                   style={{ marginTop: '16px', borderRadius: '6px' }}>
                <Text weight="bold" appearance="danger">
                  ⚠️ {latestRun.regression_alerts.length} Regression(s) Detected
                </Text>
                {latestRun.regression_alerts.map((alert, idx) => (
                  <Box key={idx} style={{ marginTop: '8px', paddingLeft: '16px' }}>
                    <Text size="small" appearance="danger">
                      {alert.test_name}: {alert.previous_score.toFixed(2)} → {alert.current_score.toFixed(2)} 
                      (↓{alert.drop.toFixed(2)})
                    </Text>
                  </Box>
                ))}
              </Box>
            )}
          </Box>
        )}
        
        <Divider />
        
        {/* QUALITY TREND */}
        <Box>
          <Heading level="h3">📈 Quality Trend (Last 10 Runs)</Heading>
          <Box padding="space.150" backgroundColor="color.background.neutral" 
               style={{ borderRadius: '8px', marginTop: '12px' }}>
            <TrendChart runs={runs} metric="composite_avg" />
          </Box>
        </Box>
        
        <Divider />
        
        {/* DETAILED TEST RESULTS */}
        {latestRun?.detailed_results && (
          <Box>
            <Heading level="h3">📋 Test Results ({latestRun.detailed_results.length})</Heading>
            <Box style={{ marginTop: '12px' }}>
              {latestRun.detailed_results.map((result, idx) => (
                <TestResultRow key={idx} result={result} />
              ))}
            </Box>
          </Box>
        )}
        
      </Stack>
    </Box>
  );
};

export default EvalDashboard;