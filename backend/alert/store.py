"""Database persistence for alert rules, history, and acknowledgements."""

from __future__ import annotations

from datetime import timezone
from uuid import uuid4

from sqlalchemy.orm import Session

from backend.alert.manager import Alert, AlertRule
from backend.models.alert import AlertRecord, AlertRuleRecord, AlertState


class AlertStore:
    """Small SQLAlchemy repository used by AlertManager in production."""

    def __init__(self, session_factory):
        self.session_factory = session_factory

    def list_rules(self) -> list[AlertRule]:
        db: Session = self.session_factory()
        try:
            rows = (
                db.query(AlertRuleRecord)
                .order_by(AlertRuleRecord.sop_id, AlertRuleRecord.step_id)
                .all()
            )
            return [
                AlertRule(
                    sop_id=row.sop_id,
                    step_id=row.step_id,
                    level=row.level,
                    escalation_count=int(row.escalation_count),
                    cooldown=int(row.cooldown),
                )
                for row in rows
            ]
        finally:
            db.close()

    def save_rule(self, rule: AlertRule) -> None:
        db: Session = self.session_factory()
        try:
            row = (
                db.query(AlertRuleRecord)
                .filter(
                    AlertRuleRecord.sop_id == rule.sop_id,
                    AlertRuleRecord.step_id == rule.step_id,
                )
                .first()
            )
            if row is None:
                row = AlertRuleRecord(
                    sop_id=rule.sop_id,
                    step_id=rule.step_id,
                )
                db.add(row)
            row.level = rule.level
            row.escalation_count = int(rule.escalation_count)
            row.cooldown = int(rule.cooldown)
            db.commit()
        finally:
            db.close()

    def delete_rule(self, sop_id: str, step_id: str) -> None:
        db: Session = self.session_factory()
        try:
            db.query(AlertRuleRecord).filter(
                AlertRuleRecord.sop_id == sop_id,
                AlertRuleRecord.step_id == step_id,
            ).delete(synchronize_session=False)
            db.commit()
        finally:
            db.close()

    def add_alert(self, alert: Alert) -> str:
        db: Session = self.session_factory()
        try:
            row = AlertRecord(
                # Temporary unique value; the durable ID derives from the
                # database-generated primary key so multiple workers cannot
                # allocate the same alert_id from private counters.
                alert_id=f"pending-{uuid4().hex}",
                level=alert.level,
                sop_id=alert.sop_id,
                step_id=alert.step_id,
                step_name=alert.step_name,
                message=alert.message,
                camera_id=alert.camera_id,
                details=dict(alert.details or {}),
                timestamp=alert.timestamp,
                acknowledged=bool(alert.acknowledged),
                repeat_count=int(alert.repeat_count),
            )
            db.add(row)
            db.flush()
            row.alert_id = f"alert-{row.id}"
            db.commit()
            return row.alert_id
        finally:
            db.close()

    @staticmethod
    def _to_alert(row: AlertRecord) -> Alert:
        timestamp = row.timestamp
        if timestamp is not None and timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=timezone.utc)
        return Alert(
            alert_id=row.alert_id,
            level=row.level,
            sop_id=row.sop_id,
            step_id=row.step_id,
            step_name=row.step_name,
            message=row.message,
            camera_id=row.camera_id,
            details=dict(row.details or {}),
            timestamp=timestamp,
            acknowledged=bool(row.acknowledged),
            repeat_count=int(row.repeat_count),
        )

    def list_alerts(self, limit: int | None = None) -> list[Alert]:
        db: Session = self.session_factory()
        try:
            query = db.query(AlertRecord).order_by(AlertRecord.id.asc())
            if limit is not None:
                rows = query.limit(max(int(limit), 0)).all()
            else:
                rows = query.all()
            return [self._to_alert(row) for row in rows]
        finally:
            db.close()

    def recent_alerts(self, limit: int = 50) -> list[Alert]:
        db: Session = self.session_factory()
        try:
            rows = (
                db.query(AlertRecord)
                .order_by(AlertRecord.id.desc())
                .limit(max(int(limit), 0))
                .all()
            )
            rows.reverse()
            return [self._to_alert(row) for row in rows]
        finally:
            db.close()

    def next_alert_number(self) -> int:
        db: Session = self.session_factory()
        try:
            rows = db.query(AlertRecord.alert_id).all()
        finally:
            db.close()
        numbers = []
        for (alert_id,) in rows:
            prefix, _, suffix = str(alert_id).partition("-")
            if prefix == "alert" and suffix.isdigit():
                numbers.append(int(suffix))
        return max(numbers, default=0) + 1

    def acknowledge(self, alert_id: str) -> bool:
        db: Session = self.session_factory()
        try:
            row = (
                db.query(AlertRecord)
                .filter(AlertRecord.alert_id == alert_id)
                .first()
            )
            if row is None:
                return False
            row.acknowledged = True
            db.commit()
            return True
        finally:
            db.close()

    def acknowledge_all(self) -> int:
        db: Session = self.session_factory()
        try:
            count = (
                db.query(AlertRecord)
                .filter(AlertRecord.acknowledged.is_(False))
                .update({AlertRecord.acknowledged: True}, synchronize_session=False)
            )
            db.commit()
            return int(count or 0)
        finally:
            db.close()

    def list_alert_states(self) -> dict[str, tuple[float, int]]:
        db: Session = self.session_factory()
        try:
            rows = db.query(AlertState).all()
            return {
                row.state_key: (
                    float(row.last_alert_time_epoch or 0.0),
                    int(row.repeat_count or 0),
                )
                for row in rows
            }
        finally:
            db.close()

    def save_alert_state(
        self,
        state_key: str,
        last_alert_time_epoch: float,
        repeat_count: int,
    ) -> None:
        db: Session = self.session_factory()
        try:
            row = db.get(AlertState, state_key)
            if row is None:
                row = AlertState(state_key=state_key)
                db.add(row)
            row.last_alert_time_epoch = float(last_alert_time_epoch)
            row.repeat_count = int(repeat_count)
            db.commit()
        finally:
            db.close()
