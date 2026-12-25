import java.io.File;
import java.util.*;
import org.semanticweb.HermiT.ReasonerFactory;
import org.semanticweb.owlapi.apibinding.OWLManager;
import org.semanticweb.owlapi.model.*;
import org.semanticweb.owlapi.model.parameters.Imports;
import org.semanticweb.owlapi.reasoner.OWLReasoner;

/** java -cp robot.jar HermitCheck.java FILE [FILE ...]: merge the files, test consistency, then test that every
 *  project class and every class used by a record can have members. Exit 0 only when both hold. */
public class HermitCheck {
    public static void main(String[] args) throws Exception {
        OWLOntologyManager m = OWLManager.createOWLOntologyManager();
        OWLOntology all = m.createOntology(IRI.create("urn:eq:consistency-check"));
        OWLOntologyLoaderConfiguration c = new OWLOntologyLoaderConfiguration()
            .setMissingImportHandlingStrategy(MissingImportHandlingStrategy.SILENT);
        for (String f : args) {
            OWLOntology o = OWLManager.createOWLOntologyManager().loadOntologyFromOntologyDocument(
                new org.semanticweb.owlapi.io.FileDocumentSource(new File(f)), c);
            m.addAxioms(all, o.getAxioms(Imports.EXCLUDED));
        }
        OWLReasoner r;
        boolean ok;
        try {
            r = new ReasonerFactory().createReasoner(all);
            ok = r.isConsistent();
        } catch (IllegalArgumentException e) {
            System.out.println("REJECTED " + e.getMessage());
            System.exit(1);
            return;
        }
        if (!ok) {
            System.out.println("INCONSISTENT");
            System.exit(1);
        }
        List<String> empty = new ArrayList<>();
        int tested = 0;
        for (OWLClass k : new TreeSet<>(all.getClassesInSignature())) {
            boolean project = k.getIRI().toString().startsWith("https://rubalkhali.science/kb/");
            if (!project && all.getClassAssertionAxioms(k).isEmpty()) continue;
            tested++;
            if (!r.isSatisfiable(k)) empty.add(k.getIRI().toString());
        }
        System.out.println((empty.isEmpty() ? "CONSISTENT" : "UNSATISFIABLE " + empty) + "; axioms " + all.getAxiomCount()
            + "; individuals " + all.getIndividualsInSignature().size() + "; classes tested " + tested);
        System.exit(empty.isEmpty() ? 0 : 1);
    }
}
