// LNReader plugin for a static site built by build.py. The __PLACEHOLDERS__ are filled in at build time.
var fetchApi = require('@libs/fetch').fetchApi;
var SITE = '__SITE__';

function get(path) {
  return fetchApi(SITE + path).then(function (r) { return r.text(); });
}
function getJson(path) {
  return get(path).then(JSON.parse);
}

exports.default = {
  id: '__ID__',
  name: '__NAME__',
  site: SITE,
  version: '1.0.0',
  icon: '',
  popularNovels: function (page) {
    return page > 1 ? Promise.resolve([]) : getJson('novels.json');
  },
  searchNovels: function (term, page) {
    if (page > 1) return Promise.resolve([]);
    var q = term.toLowerCase();
    return getJson('novels.json').then(function (novels) {
      return novels.filter(function (n) { return n.name.toLowerCase().indexOf(q) !== -1; });
    });
  },
  parseNovel: function (path) {
    return getJson(path + 'index.json');
  },
  parseChapter: function (path) {
    return get(path);
  },
};
