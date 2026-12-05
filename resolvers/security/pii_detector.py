import os
import re
import json
import logging
import hashlib
from typing import Any, Dict, List, Tuple, Optional
from dataclasses import dataclass
from enum import Enum

logger = logging.getLogger()


# ==========================================
# CONFIG
# ==========================================
PII_DETECTION_ENABLED = os.environ.get("PII_DETECTION_ENABLED", "true").lower() == "true"
PII_REDACTION_STRATEGY = os.environ.get("PII_REDACTION_STRATEGY", "placeholder")
# Options: "placeholder", "hash", "mask", "remove"

# Common PII patterns (regex-based detection)
PII_PATTERNS = {
    "email": {
        "pattern": r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b",
        "replacement": "[EMAIL_REDACTED]",
        "severity": "high"
    },
    "phone_us": {
        "pattern": r"\b(\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b",
        "replacement": "[PHONE_REDACTED]",
        "severity": "high"
    },
    "phone_intl": {
        "pattern": r"\+\d{1,3}[-.\s]?\d{3,14}(?:[-.\s]\d{3,14})*",
        "replacement": "[PHONE_REDACTED]",
        "severity": "high"
    },
    "ssn": {
        "pattern": r"\b\d{3}-\d{2}-\d{4}\b",
        "replacement": "[SSN_REDACTED]",
        "severity": "critical"
    },
    "credit_card": {
        "pattern": r"\b(?:\d{4}[-\s]?){3}\d{4}\b",
        "replacement": "[CREDIT_CARD_REDACTED]",
        "severity": "critical"
    },
    "ip_address": {
        "pattern": r"\b(?:\d{1,3}\.){3}\d{1,3}\b",
        "replacement": "[IP_REDACTED]",
        "severity": "medium"
    },
    "aws_key": {
        "pattern": r"\bAKIA[0-9A-Z]{16}\b",
        "replacement": "[AWS_KEY_REDACTED]",
        "severity": "critical"
    },
    "api_key_generic": {
        "pattern": r"(?i)(api[_-]?key|apikey|secret[_-]?key|token|password)\s*[:=]\s*['\"]?([A-Za-z0-9_\-]{20,})['\"]?",
        "replacement": "[SECRET_REDACTED]",
        "severity": "critical"
    },
    "bitcoin_address": {
        "pattern": r"\b[13][a-km-zA-HJ-NP-Z1-9]{25,34}\b",
        "replacement": "[CRYPTO_ADDRESS_REDACTED]",
        "severity": "medium"
    },
    "date_of_birth": {
        "pattern": r"\b(?:DOB|Date of Birth|Birthdate)\s*[:=]\s*(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})",
        "replacement": "[DOB_REDACTED]",
        "severity": "high"
    }
}


# ==========================================
# DATA STRUCTURES
# ==========================================
class PIISeverity(Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


@dataclass
class PIIFinding:
    """A single PII finding in the content."""
    pii_type: str
    original_text: str
    start_position: int
    end_position: int
    severity: PIISeverity
    replacement: str


@dataclass
class PIIReport:
    """Complete PII scan report."""
    original_content: str
    redacted_content: str
    findings: List[PIIFinding]
    total_findings: int
    pii_detected: bool
    scan_timestamp: str
    content_hash: str
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "redacted_content": self.redacted_content,
            "total_findings": self.total_findings,
            "pii_detected": self.pii_detected,
            "findings_summary": [
                {
                    "type": f.pii_type,
                    "severity": f.severity.value,
                    "position": f"{f.start_position}-{f.end_position}"
                }
                for f in self.findings
            ],
            "scan_timestamp": self.scan_timestamp,
            "content_hash": self.content_hash
        }


# ==========================================
# PII DETECTOR
# ==========================================
class PIIDetector:
    """
    Detects and redacts PII from text content before sending to external APIs.
    Uses regex-based detection for common PII patterns.
    """
    
    def __init__(self):
        self.patterns = PII_PATTERNS
        self._compile_patterns()
    
    def _compile_patterns(self):
        """Pre-compile regex patterns for performance."""
        self._compiled = {}
        for pii_type, config in self.patterns.items():
            try:
                self._compiled[pii_type] = {
                    "regex": re.compile(config["pattern"]),
                    "replacement": config["replacement"],
                    "severity": PIISeverity(config["severity"])
                }
            except re.error as e:
                logger.error(f"Invalid regex pattern for {pii_type}: {e}")
    
    def scan(self, content: str) -> PIIReport:
        """
        Scans content for PII and returns a report with redacted version.
        
        Args:
            content: The text content to scan
        
        Returns:
            PIIReport with findings and redacted content
        """
        import datetime
        
        if not PII_DETECTION_ENABLED:
            return PIIReport(
                original_content=content,
                redacted_content=content,
                findings=[],
                total_findings=0,
                pii_detected=False,
                scan_timestamp=datetime.datetime.utcnow().isoformat() + "Z",
                content_hash=self._hash_content(content)
            )
        
        findings: List[PIIFinding] = []
        redacted = content
        
        # Scan for each PII type
        for pii_type, config in self._compiled.items():
            regex = config["regex"]
            replacement = config["replacement"]
            severity = config["severity"]
            
            for match in regex.finditer(content):
                finding = PIIFinding(
                    pii_type=pii_type,
                    original_text=match.group(0),
                    start_position=match.start(),
                    end_position=match.end(),
                    severity=severity,
                    replacement=replacement
                )
                findings.append(finding)
        
        # Sort findings by position (descending) to replace from end to start
        findings.sort(key=lambda f: f.start_position, reverse=True)
        
        # Apply redactions
        for finding in findings:
            replacement = self._get_replacement(finding)
            redacted = (
                redacted[:finding.start_position] +
                replacement +
                redacted[finding.end_position:]
            )
        
        # Reverse findings for chronological order in report
        findings.sort(key=lambda f: f.start_position)
        
        return PIIReport(
            original_content=content,
            redacted_content=redacted,
            findings=findings,
            total_findings=len(findings),
            pii_detected=len(findings) > 0,
            scan_timestamp=datetime.datetime.utcnow().isoformat() + "Z",
            content_hash=self._hash_content(content)
        )
    
    def _get_replacement(self, finding: PIIFinding) -> str:
        """Get the replacement string based on the configured strategy."""
        if PII_REDACTION_STRATEGY == "placeholder":
            return finding.replacement
        
        elif PII_REDACTION_STRATEGY == "hash":
            # Hash the PII so it's not recoverable but still identifiable
            hash_val = hashlib.sha256(finding.original_text.encode()).hexdigest()[:8]
            return f"[{finding.pii_type.upper()}_HASH_{hash_val}]"
        
        elif PII_REDACTION_STRATEGY == "mask":
            # Keep first/last chars, mask the middle
            text = finding.original_text
            if len(text) <= 4:
                return "*" * len(text)
            return text[0] + "*" * (len(text) - 2) + text[-1]
        
        elif PII_REDACTION_STRATEGY == "remove":
            return ""
        
        return finding.replacement
    
    @staticmethod
    def _hash_content(content: str) -> str:
        """Generate a hash of the content for tracking."""
        return hashlib.sha256(content.encode()).hexdigest()[:16]
    
    def scan_dict(self, data: Dict[str, Any]) -> Tuple[Dict[str, Any], PIIReport]:
        """
        Scans all string values in a dictionary for PII.
        Returns the redacted dict and a combined report.
        """
        import datetime
        
        all_findings = []
        redacted_data = {}
        
        for key, value in data.items():
            if isinstance(value, str):
                report = self.scan(value)
                redacted_data[key] = report.redacted_content
                all_findings.extend(report.findings)
            elif isinstance(value, dict):
                redacted_sub, sub_report = self.scan_dict(value)
                redacted_data[key] = redacted_sub
                all_findings.extend(sub_report.findings)
            elif isinstance(value, list):
                redacted_list = []
                for item in value:
                    if isinstance(item, str):
                        report = self.scan(item)
                        redacted_list.append(report.redacted_content)
                        all_findings.extend(report.findings)
                    else:
                        redacted_list.append(item)
                redacted_data[key] = redacted_list
            else:
                redacted_data[key] = value
        
        combined_report = PIIReport(
            original_content=json.dumps(data),
            redacted_content=json.dumps(redacted_data),
            findings=all_findings,
            total_findings=len(all_findings),
            pii_detected=len(all_findings) > 0,
            scan_timestamp=datetime.datetime.utcnow().isoformat() + "Z",
            content_hash=self._hash_content(json.dumps(data))
        )
        
        return redacted_data, combined_report


# ==========================================
# SHARED INSTANCE
# ==========================================
_pii_detector = None


def get_pii_detector() -> PIIDetector:
    """Get the shared PII detector instance."""
    global _pii_detector
    if _pii_detector is None:
        _pii_detector = PIIDetector()
    return _pii_detector


def scan_for_pii(content: str) -> PIIReport:
    """Convenience function to scan content for PII."""
    return get_pii_detector().scan(content)


def scan_dict_for_pii(data: Dict[str, Any]) -> Tuple[Dict[str, Any], PIIReport]:
    """Convenience function to scan a dict for PII."""
    return get_pii_detector().scan_dict(data)