// Static markup only. File names and CIF fields are inserted using textContent.
export const layout = `<div class="desk">
<header><a class="brand mark" aria-label="Sci Vector"><img alt="" width="34" height="34"><img class="wordmark" alt="Sci Vector" width="429" height="73"><i></i><span>Crystals</span></a>
<div id="open">
  <form id="lookup" aria-label="Find a crystal by ID">
    <label class="db"><select id="database" aria-label="Database"><option>COD</option><option>CCDC</option></select><span>⌄</span></label>
    <input id="entry" type="text" maxlength="100" autocomplete="off" spellcheck="false" aria-label="COD ID, CCDC number or CCDC DOI" placeholder="7-digit ID">
    <button id="find">Draw</button>
  </form>
  <button id="pick">Open CIF</button><input type="file" aria-label="Open a local crystal structure" id="upload" accept=".cif">
</div>
<div class="tools"><a id="back" class="brand" href="molecules.html">Molecules</a><a id="chemistry" class="brand" hidden href="chemistry.html">Chemistry</a><button id="close" hidden>Close</button>
<button class="plain" id="compare"><svg viewBox="0 0 24 24"><path d="M3 4h18v16H3zM12 4v16"/></svg>Compare</button>
<details id="save"><summary>Export<svg viewBox="0 0 24 24"><path d="M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5"/></svg></summary>
<div id="formats"><button data-fmt="pptx">PowerPoint<small>Editable</small></button><button data-fmt="svg">SVG<small>Vector</small></button><button data-fmt="png">PNG<small>2×</small></button><button data-fmt="json">Studio<small>Graph</small></button></div></details><button id="commit" hidden>Create project</button>
</div></header>
<div id="sources">
  <div id="quick">
    <div class="examples"><span>Try COD</span><button id="sample" data-cod="7050897">Aspirin <small>7050897</small></button><button data-cod="4501704">Benzene <small>4501704</small></button><button data-cod="2300557">Sucrose <small>2300557</small></button></div>
    <button id="saved" aria-expanded="false" aria-controls="library">Saved CIFs</button>
  </div>
  <div id="notice" hidden><div role="status" id="result"></div><a id="official" target="_blank" rel="noopener noreferrer" hidden></a><button id="useCCDC" hidden>Use CCDC</button><button id="dismiss" aria-label="Dismiss lookup">×</button></div>
  <div id="library" hidden>
    <div class="store"><span>Keep a copy of the entire CIF, including all blocks, in this browser profile. Use a private device.</span><button id="remember">Save this CIF</button></div>
    <div id="savedList"></div><div id="storageMsg" role="status"></div>
  </div>
</div>
<main>
<section class="image">
  <div class="heading">
    <div class="name"><div id="code"></div><h1 id="subject"></h1></div>
    <label class="switcher"><select id="specimen" aria-label="Data block"></select><span>⌄</span></label>
  </div>
  <div class="view-bar"><div id="views" role="group" aria-label="Crystal view"></div><button id="linkSites" aria-pressed="false" hidden>Linked views</button></div>
  <div id="linkedArt" hidden></div>
  <div id="stage" tabindex="0" aria-label="Drag to turn. Arrow keys rotate. Double-click to reset.">
    <div class="pane" id="before" hidden><div class="label"></div><div class="art"></div></div>
    <div class="pane" id="after"><div class="label"></div><div class="art"></div></div>
    <div class="bottom"><span id="help">Drag to turn</span><button id="reset" class="plain" title="Reset angle" aria-label="Reset angle"><svg viewBox="0 0 24 24"><path d="M4 11a8 8 0 1 1 2 6M4 5v6h6"/></svg></button></div>
  </div>
  <div id="under"><div id="legend" role="group" aria-label="Spotlight an element"></div><label id="accentRow" hidden><input id="accent" type="checkbox" checked> Highlight one molecule</label><label id="contactRow"><input id="contacts" type="checkbox" checked> Ag···Ag contacts</label><label id="hRow"><input type="checkbox" id="hydrogen">Hydrogen</label></div>
  <div class="credit" id="note"></div><div class="credit">Private Studio projects include the full CIF when transferred. Check the selected coordinates and contacts before publication.</div>
</section>
<aside><div id="linkedTools" hidden>
  <div class="site-head"><div><span>Selected site</span><h2 id="linkName"></h2></div>
    <div><button id="linkUndo" title="Undo selection or layout">Undo</button><button id="linkRedo" title="Redo selection or layout">Redo</button></div>
  </div>
  <div id="linkLocation"></div>
  <label for="linkedSite">Pick an atom in any view</label>
  <select id="linkedSite" aria-label="Site and image"></select>
  <div class="plate-option" role="group" aria-label="Selection range"><span>Show</span><div>
    <button data-setting="scope" data-value="all">With copies</button><button data-setting="scope" data-value="instance">Instance only</button>
  </div></div>
  <div class="plate-option" role="group" aria-label="Packing window"><span>Unit cell</span><div>
    <button data-setting="cell" data-value="0">Original</button><button data-setting="cell" data-value="1">Adjacent +b</button>
  </div></div>
  <div class="plate-option" role="group" aria-label="Plate width"><span>Layout</span><div>
    <button data-setting="width" data-value="89">89 mm</button><button data-setting="width" data-value="183">183 mm</button>
  </div></div>
  <dl id="linkCounts" aria-live="polite"></dl>
  <p class="credit">The blue dot marks the selected instance. Open rings mark symmetry or translation copies. A neighbouring cell repeats the pattern at different coordinates.</p>
</div>
<div id="styles"><div class="row"><h2>Drawing style</h2><span id="count"></span></div>
<div id="looks" role="group" aria-label="Drawing style"></div>
<div id="fit"><label for="size">Atom size</label><input type="range" min="65" max="130" value="100" id="size"><button class="plain" id="scaleReset">100%</button></div>
</div>
<p id="message" role="status"></p>
</aside>
</main>
<footer><span>SCI VECTOR &nbsp; / &nbsp; CRYSTALS</span><span id="source"></span></footer>
</div>`;
