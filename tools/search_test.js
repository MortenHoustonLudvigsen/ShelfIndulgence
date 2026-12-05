#!/usr/bin/env node
"use strict";
const assert = require("assert");
const s = require("./search.js");

const index = {
  authors: [
    { name: "Frank Herbert", surname: "Herbert", genre: "Science Fiction", url: "authors/frank-herbert.html" },
    { name: "Cixin Liu", surname: "Liu", genre: "Science Fiction", url: "authors/cixin-liu.html" },
    { name: "Anne McCaffrey", surname: "McCaffrey", genre: "Science Fantasy", url: "authors/anne-mccaffrey.html" },
    { name: "Iain M. Banks", surname: "Banks", genre: "Space Opera", url: "authors/iain-m-banks.html" },
  ],
  series: [
    { name: "Dune", author: "Frank Herbert", year: 1965, url: "series/frank-herbert/dune.html" },
    { name: "Dragonriders of Pern", author: "Anne McCaffrey", year: 1968, url: "series/anne-mccaffrey/dragonriders-of-pern.html" },
    { name: "The Culture", author: "Iain M. Banks", year: 1987, url: "series/iain-m-banks/the-culture.html" },
  ],
  books: [
    { title: "Dune", series: "Dune", n: "1", author: "Frank Herbert", owned: true, url: "series/frank-herbert/dune.html#book-1" },
    { title: "Dune Messiah", series: "Dune", n: "2", author: "Frank Herbert", owned: true, url: "series/frank-herbert/dune.html#book-2" },
    { title: "Children of Dune", series: "Dune", n: "3", author: "Frank Herbert", owned: false, url: "series/frank-herbert/dune.html#book-3" },
    { title: "Dragonflight", series: "Dragonriders of Pern", n: "1", author: "Anne McCaffrey", owned: true, url: "series/anne-mccaffrey/dragonriders-of-pern.html#book-1" },
    { title: "Über Reality", series: "Test", n: "1", author: "Café Author", owned: false, url: "series/x/y.html#book-1" },
    { title: "Mordant's Need", series: "Mordant's Need", n: "1", author: "Stephen R. Donaldson", owned: false, url: "series/stephen-r-donaldson/mordant-s-need.html#book-1" },
    { title: "Childhood's End", series: "", author: "Arthur C. Clarke", standalone: true, url: "authors/arthur-c-clarke.html#standalone-childhoods-end" },
  ]
};

function titles(groups, type) {
  const key = type === "books" ? "title" : "name";
  return groups[type].map((x) => x[key]);
}

// fold / diacritics
assert.strictEqual(s.fold("Über Café"), "uber cafe");
assert.strictEqual(s.fold("DUNE"), "dune");
assert.deepStrictEqual(s.tokens("Mordant's Need"), ["mordants", "need"]);
assert.deepStrictEqual(s.queryWords("  Dune  HERB "), ["dune", "herb"]);

// prefix, all words, case, author + title fields
const dune = s.searchIndex(index, "dune");
assert.ok(titles(dune, "series").includes("Dune"));
assert.ok(titles(dune, "books").includes("Dune"));
assert.ok(titles(dune, "books").includes("Dune Messiah"));
assert.ok(titles(dune, "books").includes("Children of Dune"));
assert.ok(!titles(dune, "authors").includes("Frank Herbert"), "author name does not contain dune");

const herb = s.searchIndex(index, "herb");
assert.ok(titles(herb, "authors").includes("Frank Herbert"), "prefix of surname/name");
assert.ok(titles(herb, "series").includes("Dune"), "series matched via author prefix");
assert.ok(titles(herb, "books").includes("Dune Messiah"), "book matched via author prefix");

const both = s.searchIndex(index, "dune herbert");
assert.ok(titles(both, "books").includes("Dune"));
assert.ok(titles(both, "series").includes("Dune"));
assert.ok(!titles(both, "books").includes("Dragonflight"));
assert.ok(!titles(both, "series").includes("The Culture"));

// case and mixed
const caps = s.searchIndex(index, "DUNE MES");
assert.ok(titles(caps, "books").includes("Dune Messiah"));
assert.ok(!titles(caps, "books").includes("Children of Dune"));

// diacritics: query without marks matches marked fields
const uber = s.searchIndex(index, "uber cafe");
assert.ok(titles(uber, "books").includes("Über Reality"));

// mid-word is not a prefix match
const mid = s.searchIndex(index, "erber");
assert.ok(!titles(mid, "authors").includes("Frank Herbert"));
assert.strictEqual(s.searchIndex(index, "light").books.length, 0, "Dragonflight is not a mid-word match for light");

// apostrophe folding
const mordant = s.searchIndex(index, "mordant");
assert.ok(titles(mordant, "books").includes("Mordant's Need"));

// standalone searchable as a book
const child = s.searchIndex(index, "childhood clarke");
assert.ok(titles(child, "books").includes("Childhood's End"));

// Mc / Banks
assert.ok(titles(s.searchIndex(index, "mccaff"), "authors").includes("Anne McCaffrey"));
assert.ok(titles(s.searchIndex(index, "iain banks"), "authors").includes("Iain M. Banks"));
assert.ok(titles(s.searchIndex(index, "banks culture"), "series").includes("The Culture"));

// empty / whitespace
assert.deepStrictEqual(s.searchIndex(index, "   "), { authors: [], series: [], books: [] });
assert.deepStrictEqual(s.searchIndex(index, ""), { authors: [], series: [], books: [] });

// cap of about 20, grouped
const many = { authors: [], series: [], books: [] };
for (let i = 0; i < 30; i++) {
  many.authors.push({ name: "Dune Author " + i, surname: "Author", url: "a"+i });
  many.series.push({ name: "Dune Series " + i, author: "X", url: "s"+i });
  many.books.push({ title: "Dune Book " + i, series: "S", author: "X", url: "b"+i });
}
const capped = s.searchIndex(many, "dune");
const total = capped.authors.length + capped.series.length + capped.books.length;
assert.ok(total <= s.MAX_RESULTS, "caps at about 20, got " + total);
assert.ok(capped.authors.length >= 1 && capped.series.length >= 1 && capped.books.length >= 1, "keeps a mix of groups");

// owned-first ordering and the "not owned" tag
{
  const oidx = {
    authors: [
      { name: "Alan Dune", surname: "Dune", genre: "SF", o: 0, url: "a1" },
      { name: "Zed Dune", surname: "Dune", genre: "SF", o: 3, url: "a2" }
    ],
    series: [],
    books: [
      { title: "Dune A", series: "S", author: "X", owned: false, url: "b1" },
      { title: "Dune B", series: "S", author: "X", owned: true, url: "b2" }
    ]
  };
  const plain = s.searchIndex(oidx, "dune");
  assert.strictEqual(plain.authors[0].name, "Alan Dune", "default order is alphabetical on ties");
  const first = s.searchIndex(oidx, "dune", { ownedFirst: true });
  assert.strictEqual(first.authors[0].name, "Zed Dune", "owned author first");
  assert.strictEqual(first.books[0].title, "Dune B", "owned book first");
  assert.ok(/not owned$/.test(s.optionLabel(oidx.books[0], "books", true).sub));
  assert.ok(!/not owned/.test(s.optionLabel(oidx.books[1], "books", true).sub));
  assert.ok(!/not owned/.test(s.optionLabel(oidx.books[0], "books", false).sub));
  assert.ok(/not owned$/.test(s.optionLabel(oidx.authors[0], "authors", true).sub));
}

// index URL carries the build id
{
  const doc = {
    getElementById() { return { getAttribute: () => "../" }; },
    querySelector(sel) { return sel.indexOf("build") >= 0 ? { getAttribute: () => "abc123def456" } : null; }
  };
  assert.strictEqual(s.indexUrlFrom(doc), "../search-index.json?v=abc123def456");
}

console.log("OK: search_test.js passed");
