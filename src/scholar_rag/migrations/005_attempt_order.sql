ALTER TABLE attempts ADD COLUMN event_order BIGINT;
WITH ordered AS (
 SELECT subject,id,slot,row_number() OVER(ORDER BY submitted,id,slot) AS seq FROM attempts
)
UPDATE attempts SET event_order = (
 SELECT seq FROM ordered WHERE ordered.subject=attempts.subject
 AND ordered.id=attempts.id AND ordered.slot=attempts.slot
);
CREATE UNIQUE INDEX attempts_by_order ON attempts(event_order)
