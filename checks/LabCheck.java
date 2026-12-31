import java.util.ArrayList;
import java.util.List;

public final class LabCheck {
    public static void main(String[] args) {
        List<String> items = new ArrayList<>();
        items.add("ok");
        if (items.size() != 1) throw new IllegalStateException("lab check failed");
        System.out.println("LabCheck OK");
    }
}
