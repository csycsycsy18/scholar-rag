CREATE TABLE materials(
 subject TEXT,
 exam_year INTEGER,
 label TEXT,
 body TEXT NOT NULL,
 PRIMARY KEY(subject,exam_year,label)
);
CREATE TABLE questions(
 qid TEXT PRIMARY KEY,
 subject TEXT NOT NULL,
 exam_year INTEGER NOT NULL CHECK(exam_year BETWEEN 1900 AND 2200),
 number INTEGER NOT NULL CHECK(number>0),
 kind TEXT NOT NULL CHECK(kind IN ('single','multiple','boolean','manual')),
 possible REAL NOT NULL CHECK(possible>0),
 material_id TEXT,
 historical INTEGER NOT NULL CHECK(historical IN(0,1)),
 payload TEXT NOT NULL,
 fingerprint TEXT NOT NULL,
 UNIQUE(subject,exam_year,number),
 UNIQUE(subject,qid),
 FOREIGN KEY(subject,exam_year,material_id) REFERENCES materials(subject,exam_year,label)
);
CREATE TABLE links(
 subject TEXT,
 qid TEXT,
 ordinal INTEGER NOT NULL CHECK(ordinal>=1),
 path TEXT NOT NULL,
 PRIMARY KEY(subject,qid,ordinal),
 UNIQUE(subject,qid,path),
 FOREIGN KEY(subject,qid) REFERENCES questions(subject,qid),
 FOREIGN KEY(subject,path) REFERENCES topics(subject,path)
);
CREATE INDEX links_topic ON links(subject,path);
CREATE TABLE regions(
 subject TEXT NOT NULL,
 qid TEXT,
 ordinal INTEGER,
 digest TEXT NOT NULL REFERENCES sources(digest),
 page INTEGER NOT NULL CHECK(page>=1),
 role TEXT NOT NULL CHECK(role IN ('question','material','solution')),
 box TEXT NOT NULL,
 PRIMARY KEY(qid,ordinal),
 FOREIGN KEY(subject,qid) REFERENCES questions(subject,qid)
)
