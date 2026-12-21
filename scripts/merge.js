'use strict'
// Inputs are ordered from the stored snapshot to the latest retrieval.
function merge(previous,incoming){
 const rows=new Map()
 for(const list of [previous,incoming])for(const p of list){
  if(typeof p.id!=='string'||!/^\d+$/.test(p.id))throw Error('Invalid X post ID')
  const old=rows.get(p.id)
  if(old&&old.author.id&&p.author.id&&old.author.id!==p.author.id)throw Error('Conflicting author for '+p.id)
  rows.set(p.id,old?{...old,...p,author:{...old.author,...p.author,avatar:p.author.avatar||old.author.avatar},likeCount:p.likeCount??old.likeCount,viewCount:p.viewCount??old.viewCount}:p)
 }
 return [...rows.values()].sort((a,b)=>Date.parse(a.createdAt)-Date.parse(b.createdAt)||a.id.localeCompare(b.id))
}
module.exports=merge
