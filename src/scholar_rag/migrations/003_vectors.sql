CREATE TABLE vectors(
 model TEXT,
 dims INTEGER CHECK(dims>0),
 signature TEXT CHECK(length(signature)=64),
 embedding {{vector}} NOT NULL,
 PRIMARY KEY(model,dims,signature)
);
CREATE TABLE representations(
 entity TEXT CHECK(entity IN ('question','chunk')),
 ref TEXT,
 channel TEXT,
 model TEXT,
 dims INTEGER,
 signature TEXT NOT NULL,
 PRIMARY KEY(entity,ref,channel,model,dims),
 FOREIGN KEY(model,dims,signature) REFERENCES vectors(model,dims,signature)
);
CREATE INDEX representations_by_model ON representations(model,dims,entity,channel)
