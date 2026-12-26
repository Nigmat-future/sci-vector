/* The letters are editing targets, printed in the margin of the live drawing. */
const vesicle={
  number:'I',title:'The vesicle',view:'A cutaway view',
  caption:'A single strand of RNA lies inside a lipid membrane. The cutaway shows the two leaflets at its edge.',
  note:'Schematic. Relative sizes are illustrative.',
  example:'Make the second receptor blue',
  keys:[
    ['a','Membrane receptors','Surface proteins',['receptor-1','receptor-2','receptor-3','receptor-4','receptor-5'],110,168,322,213],
    ['b','Lipid bilayer','Outer surface and cut edge',['shell','rim'],77,446,499,450],
    ['c','RNA strand','Single-stranded RNA',['rna'],1332,318,932,395],
    ['d','Lumen','Interior of the vesicle',['lumen'],1264,921,967,707]
  ]
};
const morpho={
  number:'II',title:'Blue morpho',view:'Dorsal view',
  caption:'The blue of a morpho wing comes largely from the way light reflects from microscopic ridges on its scales.',
  note:'Illustrative specimen. Details are schematic.',
  example:'Move the right forewing up by 50 px',
  keys:[
    ['a','Forewings','The forward pair',['forewing-left','forewing-right'],75,430,317,348],
    ['b','Hindwings','The rounded lower pair',['hindwing-left','hindwing-right'],130,901,390,775],
    ['c','Antennae','Clubbed sensory organs',['antenna-right','antenna-left'],1023,89,856,214],
    ['d','Abdomen','Segmented posterior body',['abdomen'],970,1020,717,709]
  ]
};
const editions=new Map([['Vesicle in section',vesicle],['Blue morpho',morpho]]);
export function plate(doc){
  if(!doc||doc.width!==1420||doc.height!==1140)return null;
  return editions.get(doc.title)||null;
}

export async function plates(section){
  const {S}=await import('./ui.js');
  const {draw}=await ({
    proof:()=>import('./plates-proof.js'),
    panels:()=>import('./plates-panels.js'),
    atlas:()=>import('./plates-atlas.js')
  })[section]();
  if(S.panel===section)return draw();
}
