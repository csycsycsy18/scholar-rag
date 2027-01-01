CREATE TABLE quizzes(
 id TEXT PRIMARY KEY,
 subject TEXT NOT NULL,
 config TEXT NOT NULL,
 started TEXT NOT NULL,
 closed TEXT,
 UNIQUE(subject,id)
);
CREATE TABLE items(
 subject TEXT,
 id TEXT,
 slot INTEGER CHECK(slot>0),
 qid TEXT NOT NULL,
 reason TEXT NOT NULL,
 PRIMARY KEY(subject,id,slot),
 UNIQUE(id,qid),
 FOREIGN KEY(subject,id) REFERENCES quizzes(subject,id),
 FOREIGN KEY(subject,qid) REFERENCES questions(subject,qid)
);
CREATE INDEX items_question ON items(subject,qid);
CREATE TABLE attempts(
 subject TEXT,
 id TEXT,
 slot INTEGER,
 submitted TEXT NOT NULL,
 response TEXT NOT NULL,
 earned REAL CHECK(earned>=0),
 credits TEXT,
 reason TEXT,
 feedback TEXT,
 PRIMARY KEY(subject,id,slot),
 FOREIGN KEY(subject,id,slot) REFERENCES items(subject,id,slot),
 CHECK((earned IS NULL)=(credits IS NULL))
);
CREATE TABLE review_events(
 id TEXT PRIMARY KEY,
 subject TEXT NOT NULL,
 path TEXT NOT NULL,
 day TEXT NOT NULL,
 event TEXT NOT NULL CHECK(event IN ('learned','reviewed')),
 FOREIGN KEY(subject,path) REFERENCES topics(subject,path)
)
