#!/usr/bin/env python3
"""Generate static schema.org, DCAT and VoID descriptions from the release manifest."""
import argparse,json
from pathlib import Path
from rdflib import Graph,Namespace,URIRef,Literal,BNode
from rdflib.namespace import RDF,RDFS,DCTERMS,XSD
LIC='https://creativecommons.org/licenses/by/4.0/'
DATA='https://rubalkhali.science/data'
DCAT=Namespace('http://www.w3.org/ns/dcat#');VOID=Namespace('http://rdfs.org/ns/void#');SPDX=Namespace('http://spdx.org/rdf/terms#')
def build(manifest,out):
 out.mkdir(parents=True,exist_ok=True);m=json.loads(manifest.read_text());V=m['version'];D=m['released_at'];DOI=m['doi'];BASE=m['definition_provenance'].rsplit('/',1)[0]+'/'
 names={'Rund Tawfiq': '0000-0002-7052-573X', 'Marwa Abdelhakim': '0000-0001-6816-2119', 'Sulaiman M. Alajel': '0000-0002-8840-6931', 'Mohammed Alarawi': '0000-0001-8986-8209', 'Hind Aldakhil': '0000-0001-9491-103X', 'Abderahmane Derouiche': '0000-0002-3241-1424', 'Daniela I. Drautz-Moses': '0000-0002-3739-0917', 'Michel Dumontier': '0000-0003-4727-9435', 'Raik Grünberg': '0000-0001-9532-6043', 'Alejandra Lopez-Velazquez': '0009-0001-2873-5311', 'Susana Martinez Arbas': '0000-0001-7309-8190', 'Kexin Niu': '0000-0002-7302-0462', 'Mark Pampuch': '0000-0003-4912-1439', 'Krishnakumar Sivakumar': '0009-0003-8029-0836', 'Tiannyu Wang': '0000-0002-9604-7895', 'Xiang Zhao': '0009-0007-8662-9406', 'Jood Zubair': '0009-0005-9532-0801', 'Martina Le-Bert Heyl': '0000-0003-0281-2515', 'Magnus Rueping': '0000-0003-4580-5227', 'Robert Hoehndorf': '0000-0001-8149-5890'}
 desc='Five-expedition desert microbiome survey of 60 core sites and 10 named locations of special interest in the Rub al-Khali, integrating 16S rRNA amplicon profiles, shotgun libraries, assemblies and 5,438 representative genomes, environmental observations, climate, archived-soil pH, soil electrical conductivity, XRF geochemistry and provenance. Version '+V+' contains asserted RDF. Project-authored data and ontology terms are CC BY 4.0; imported vocabularies retain their source licences.'
 title="Rub al-Khali microbial survey and knowledge graph, version "+V
 people=[{'@type':'Person','name':n,**({'@id':'https://orcid.org/'+o} if o else {})} for n,o in names.items()]
 payload={'@context':'https://schema.org/','@type':'Dataset','@id':DOI,'identifier':DOI,'name':title,'description':desc,'url':DATA,'version':V,'datePublished':D,'dateModified':D,'license':LIC,'isAccessibleForFree':True,'inLanguage':'en','creator':people,'publisher':{'@type':'Organization','name':'Bio-Ontology Research Group, KAUST','url':'https://borg.kaust.edu.sa/'},'keywords':['desert microbiome','16S rRNA amplicon','metagenome-assembled genomes','Rub al-Khali','Empty Quarter','XRF geochemistry','knowledge graph','OWL ontology','Saudi Arabia'],'spatialCoverage':{'@type':'Place','name':'Rub al-Khali (Empty Quarter), Saudi Arabia'},'temporalCoverage':'2022/2026','variableMeasured':['taxon read abundance','XRF analyte concentration','temperature','atmospheric pressure','relative humidity','monthly precipitation','archived-soil pH','soil electrical conductivity'],'subjectOf':{'@type':'SoftwareSourceCode','codeRepository':m['source_repository']},'distribution':[]}
 g=Graph();g.bind('dcat',DCAT);g.bind('void',VOID);g.bind('dct',DCTERMS);g.bind('spdx',SPDX);s=URIRef(payload['@id'])
 for t in (DCAT.Dataset,VOID.Dataset):g.add((s,RDF.type,t))
 for p,o in [(DCTERMS.title,Literal(title,lang='en')),(DCTERMS.description,Literal(desc,lang='en')),(DCTERMS.license,URIRef(LIC)),(DCTERMS.accessRights,URIRef('http://publications.europa.eu/resource/authority/access-right/PUBLIC')),(DCTERMS.issued,Literal(D,datatype=XSD.date)),(DCTERMS.modified,Literal(D,datatype=XSD.date)),(DCAT.version,Literal(V)),(DCAT.landingPage,URIRef(DATA)),(DCTERMS.publisher,URIRef('https://borg.kaust.edu.sa/')),(DCTERMS.isVersionOf,URIRef(DATA)),(DCTERMS.replaces,URIRef(m['previous_release'])),(VOID.triples,Literal(m['counts']['asserted'])),(VOID.sparqlEndpoint,URIRef('https://rubalkhali.science/sparql')),(VOID.uriSpace,Literal('https://rubalkhali.science/kb/')),(VOID.vocabulary,URIRef('https://rubalkhali.science/kb/')),(DCTERMS.provenance,URIRef(BASE+'definition-provenance.json'))]:g.add((s,p,o))
 for person in people:
  node=URIRef(person['@id']) if '@id' in person else BNode();g.add((s,DCTERMS.creator,node));g.add((node,RDFS.label,Literal(person['name'])))
 service=URIRef('https://rubalkhali.science/sparql');g.add((service,RDF.type,DCAT.DataService));g.add((service,DCAT.endpointURL,service));g.add((service,DCAT.servesDataset,s));g.add((service,DCTERMS.title,Literal('Read-only SPARQL endpoint')))
 for i,f in enumerate(m['files']):
  if f['kind']=='source':continue
  d=URIRef(DOI+'#distribution-'+str(i));url=URIRef(f['url']);g.add((s,DCAT.distribution,d));g.add((d,RDF.type,DCAT.Distribution))
  for p,o in [(DCTERMS.title,Literal(f['name'])),(DCAT.downloadURL,url),(DCAT.accessURL,url),(DCAT.byteSize,Literal(f['bytes'],datatype=XSD.decimal)),(DCAT.mediaType,URIRef('https://www.iana.org/assignments/media-types/'+f['media_type'])),(DCTERMS.license,URIRef(LIC)),(DCTERMS.rights,Literal('Project content CC BY 4.0; third-party content retains the licences in THIRD_PARTY_ATTRIBUTIONS.json.'))]:g.add((d,p,o))
  checksum=BNode();g.add((d,SPDX.checksum,checksum));g.add((checksum,RDF.type,SPDX.Checksum));g.add((checksum,SPDX.algorithm,SPDX.checksumAlgorithm_sha256));g.add((checksum,SPDX.checksumValue,Literal(f['sha256'],datatype=XSD.hexBinary)))
  if f['kind']=='asserted':g.add((s,VOID.dataDump,url))
  payload['distribution'].append({'@type':'DataDownload','name':f['name'],'description':f['description'],'contentUrl':f['url'],'encodingFormat':f['media_type'],'contentSize':str(f['bytes'])+' bytes','license':LIC})
 modules=json.loads((manifest.parent/'input-modules-manifest.json').read_text())
 for rec in modules['records']:g.add((s,DCTERMS.hasPart,URIRef(DOI+'#module-'+rec['file'])))
 (out/'dataset.json').write_text(json.dumps(payload,indent=2,ensure_ascii=False)+'\n');(out/'dataset.jsonld').write_text(json.dumps(payload,indent=2,ensure_ascii=False)+'\n')
 g.serialize(out/'dataset.ttl',format='turtle');g.serialize(out/'void.ttl',format='turtle')
 print('Generated static schema.org/DCAT/VoID metadata')
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--manifest',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();build(a.manifest,a.output)
