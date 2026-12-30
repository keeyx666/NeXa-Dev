package com.nexa.dev;

import java.util.EnumSet;
import static com.nexa.dev.Lab.*;

public class LabCheck {
    public static void main(String[] args) {
        EnumSet<Model> active = EnumSet.allOf(Model.class);
        Lab lab = new Lab(active::contains);
        Model[] staleCatalog = active.toArray(new Model[0]);
        for (Task task : Task.values()) {
            Comparison normal = lab.compare(task, false);
            Comparison swapped = lab.compare(task, true);
            if (normal.first != swapped.second || !normal.a.equals(swapped.b)
                    || !normal.b.equals(swapped.a) || normal.a.equals(normal.b)) throw new AssertionError();
        }
        for (Model model : staleCatalog) {
            active.remove(model);
            try { lab.execute(model, Task.CODE); throw new AssertionError("stale model allowed"); }
            catch (SecurityException expected) { /* expected */ }
            try { lab.compare(Task.EDIT, true); throw new AssertionError("comparison allowed"); }
            catch (SecurityException expected) { /* expected */ }
            active.add(model);
            if (lab.execute(model, Task.CODE).isEmpty()) throw new AssertionError();
        }
        System.out.println("Fixture order, access revocation and restoration passed");
    }
}
