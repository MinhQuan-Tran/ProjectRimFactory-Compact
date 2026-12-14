using System;
using RimWorld;
using UnityEngine;
using Verse;

namespace ProjectRimFactoryCompact
{
    /// <summary>Asks for a storage network name (new network or rename). Names are unique per map.</summary>
    public class Dialog_NameNetwork : Window
    {
        private const int MaxLength = 28;

        private readonly string original;
        private readonly CompactStorageMapComponent comp;
        private readonly Action<string> onAccept;
        private string current;
        private bool focused;

        public Dialog_NameNetwork(string initial, CompactStorageMapComponent comp, Action<string> onAccept)
        {
            original = initial;
            current = initial;
            this.comp = comp;
            this.onAccept = onAccept;
            forcePause = true;
            doCloseX = true;
            absorbInputAroundWindow = true;
            closeOnClickedOutside = true;
            closeOnAccept = false;
        }

        public override Vector2 InitialSize => new Vector2(320f, 175f);

        public override void DoWindowContents(Rect inRect)
        {
            Text.Font = GameFont.Small;
            var enter = Event.current.type == EventType.KeyDown &&
                        (Event.current.keyCode == KeyCode.Return || Event.current.keyCode == KeyCode.KeypadEnter);
            if (enter) Event.current.Use();

            Widgets.Label(new Rect(0f, 0f, inRect.width, 30f), "PRFC_Network_NamePrompt".Translate());
            GUI.SetNextControlName("PRFC_NetworkName");
            var text = Widgets.TextField(new Rect(0f, 35f, inRect.width, 35f), current);
            if (text.Length <= MaxLength) current = text;
            if (!focused)
            {
                UI.FocusControl("PRFC_NetworkName", this);
                focused = true;
            }

            if (Widgets.ButtonText(new Rect(15f, inRect.height - 35f - 10f, inRect.width - 30f, 35f), "OK".Translate()) || enter)
            {
                var name = current?.Trim();
                if (name.NullOrEmpty())
                {
                    Messages.Message("PRFC_Network_NameEmpty".Translate(), MessageTypeDefOf.RejectInput, false);
                }
                else if (name != original && comp != null && comp.NetworkNameInUse(name))
                {
                    Messages.Message("PRFC_Network_NameTaken".Translate(name), MessageTypeDefOf.RejectInput, false);
                }
                else
                {
                    onAccept?.Invoke(name);
                    Close();
                }
            }
        }
    }
}
