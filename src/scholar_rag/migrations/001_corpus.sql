CREATE TABLE sources(
 digest TEXT PRIMARY KEY CHECK(length(digest)=64),
 raw {{bytes}} NOT NULL,
 media TEXT NOT NULL
);
CREATE TABLE chunks(
 digest TEXT REFERENCES sources(digest),
 seq INTEGER CHECK(seq>=1),
 section TEXT NOT NULL CHECK(section IN ('body','appendix')),
 page INTEGER,
 first_line INTEGER NOT NULL,
 last_line INTEGER NOT NULL,
 heading TEXT NOT NULL,
 body TEXT NOT NULL,
 PRIMARY KEY(digest,seq),
 CHECK(last_line>=first_line AND first_line>0)
);
CREATE TABLE revisions(
 doc_key TEXT,
 revision INTEGER CHECK(revision>=1),
 subject TEXT NOT NULL,
 filename TEXT NOT NULL,
 digest TEXT NOT NULL REFERENCES sources(digest),
 PRIMARY KEY(doc_key,revision),
 UNIQUE(doc_key,digest),
 UNIQUE(doc_key,revision,subject,digest)
);
CREATE TABLE version_events(
 doc_key TEXT,
 generation INTEGER CHECK(generation>=1),
 revision INTEGER NOT NULL,
 action TEXT NOT NULL CHECK(action IN ('import','activate')),
 PRIMARY KEY(doc_key,generation),
 UNIQUE(doc_key,generation,revision),
 FOREIGN KEY(doc_key,revision) REFERENCES revisions(doc_key,revision)
);
CREATE TABLE heads(
 doc_key TEXT PRIMARY KEY,
 generation INTEGER NOT NULL,
 revision INTEGER NOT NULL,
 FOREIGN KEY(doc_key,generation,revision) REFERENCES version_events(doc_key,generation,revision)
);
CREATE TABLE topics(
 subject TEXT,
 path TEXT,
 PRIMARY KEY(subject,path)
);
CREATE TABLE outline_links(
 subject TEXT,
 path TEXT,
 doc_key TEXT,
 revision INTEGER NOT NULL,
 digest TEXT,
 seq INTEGER,
 PRIMARY KEY(subject,path,doc_key,digest,seq),
 FOREIGN KEY(subject,path) REFERENCES topics(subject,path),
 FOREIGN KEY(doc_key,revision,subject,digest) REFERENCES revisions(doc_key,revision,subject,digest),
 FOREIGN KEY(digest,seq) REFERENCES chunks(digest,seq)
)
