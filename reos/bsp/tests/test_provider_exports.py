#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
import importlib.util
from pathlib import Path
import unittest
import tempfile
spec=importlib.util.spec_from_file_location("build_modules",Path(__file__).resolve().parents[1]/"build-modules.py")
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
BASE=b"0x12345678\tmodule_layout\tvmlinux\tEXPORT_SYMBOL\t\n"
PROVIDER=b"0xabcdef01\tmmrm_request\t/path/driver/msm-mmrm\tEXPORT_SYMBOL_GPL\t\n"
class Tests(unittest.TestCase):
    def test_merge(self):
        combined,n=m.combined_exports(BASE,[(PROVIDER,"msm_mmrm")])
        self.assertEqual(n,1)
        self.assertEqual(m.audit.sym.parse(combined)["mmrm_request"]["crc"],"0xabcdef01")
    def test_no_provider(self): self.assertEqual(m.combined_exports(BASE,[]),(BASE,0))
    def test_duplicate(self):
        with self.assertRaisesRegex(ValueError,"duplicate export"): m.combined_exports(BASE,[(PROVIDER,"msm_mmrm"),(PROVIDER,"msm_mmrm")])
    def test_wrong_owner(self):
        with self.assertRaisesRegex(ValueError,"owner"): m.combined_exports(BASE,[(PROVIDER,"another")])
    def test_invalid_crc(self):
        with self.assertRaisesRegex(ValueError,"invalid export"): m.combined_exports(BASE,[(PROVIDER.replace(b"0xabcdef01",b"bad"),"msm_mmrm")])
    def test_empty(self):
        with self.assertRaisesRegex(ValueError,"size"): m.combined_exports(BASE,[(b"","msm_mmrm")])
    def test_group_owners(self):
        p=PROVIDER+b"0x00000001\tother_request\t/path/other\tEXPORT_SYMBOL\t\n"
        self.assertEqual(m.combined_exports(BASE,[(p,["msm_mmrm","other"])])[1],2)
        with self.assertRaisesRegex(ValueError,"owner"): m.combined_exports(BASE,[(p,["msm_mmrm"])])
    def test_group_outputs(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            (root/"a.ko").write_bytes(b"fixture")
            self.assertEqual(set(m.module_outputs(root,["a.ko"])),{"a.ko"})
            with self.assertRaisesRegex(ValueError,"missing group"): m.module_outputs(root,["b.ko"])
            (root/"sub").mkdir()
            (root/"sub/a.ko").write_bytes(b"fixture")
            with self.assertRaisesRegex(ValueError,"duplicate group"): m.module_outputs(root,["a.ko"])
    def test_group_symlink(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            (root/"file").write_bytes(b"fixture")
            (root/"a.ko").symlink_to(root/"file")
            with self.assertRaisesRegex(ValueError,"invalid group"): m.module_outputs(root,["a.ko"])
    def test_display_parent(self):
        args=m.build_arguments({"root_variable":"DISPLAY_ROOT","build_options":"display"},Path("/modules/display/msm"),Path("/kernel"))
        self.assertIn("DISPLAY_ROOT=/modules/display",args)
        self.assertIn("KERNEL_ROOT=/kernel",args)
    def test_audio_options(self):
        args=m.build_arguments({"root_variable":"AUDIO_ROOT","build_options":"audio"},Path("/audio"),Path("/kernel"))
        self.assertIn("MODNAME=audio_dlkm",args)
        self.assertIn("TARGET_PRODUCT=ingres",args)
    def test_dependency_order(self):
        specs=[{"id":"a","exports_provider":True},{"id":"b","exports_provider":True,"providers":["a"]},
               {"id":"c","providers":["a","b"]}]
        self.assertEqual(m.dependency_order(specs),specs)
        with self.assertRaisesRegex(ValueError,"precede"): m.dependency_order(specs[::-1])
        with self.assertRaisesRegex(ValueError,"transitive"): m.dependency_order(specs[:2]+[{"id":"c","providers":["b"]}])
    def test_actual_lock_graph(self):
        self.assertEqual(m.dependency_order(m.LOCK["modules"]),m.LOCK["modules"])
    def test_rmnet_perf(self):
        spec={"root_variable":"RMNET_CORE_PATH","build_options":"rmnet_ext","extension":"perf"}
        args=m.build_arguments(spec,Path("/modules/qcom/opensource/datarmnet-ext/perf"),Path("/kernel"))
        self.assertIn("RMNET_CORE_INC_DIR=/modules/qcom/opensource/datarmnet/core",args)
        self.assertIn("RMNET_SHS_INC_DIR=/modules/qcom/opensource/datarmnet-ext/shs",args)
        self.assertIn("CONFIG_RMNET_PERF=m",args)
    def test_wlan_profiles(self):
        import hashlib
        import copy
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            base=root/"qcom/opensource/wlan/qcacld-3.0"
            (base/"configs").mkdir(parents=True)
            profiles=copy.deepcopy(m.LOCK["wlan_profiles_research"])
            for p in profiles:
                raw=("CONFIG_CNSS_"+p["profile"].upper()+" := y\n").encode()
                (base/p["config"]).write_bytes(raw)
                (base/p["alias"]).symlink_to(".")
                p["config_blob"]=hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()
            self.assertEqual(len(m.wlan_inventory(root,profiles)),2)
            (base/profiles[0]["config"]).write_bytes(b"bad")
            with self.assertRaisesRegex(ValueError,"identity"): m.wlan_inventory(root,profiles)
    def test_wlan_arguments(self):
        for name in ("qca6490","qca6750"):
            args=m.wlan_arguments(name,Path("/isolated/wlan"))
            self.assertIn("WLAN_PROFILE="+name,args)
            self.assertIn("DYNAMIC_SINGLE_CHIP="+name,args)
            self.assertIn("MODNAME=qca_cld3_"+name,args)
            self.assertIn("WLAN_ROOT=/isolated/wlan",args)
        with self.assertRaisesRegex(ValueError,"chipset"): m.wlan_arguments("unknown",Path("/wlan"))
    def test_wlan_checkout(self):
        import copy
        import hashlib
        def oid(raw): return hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            base=root/"qcom/opensource/wlan/qcacld-3.0"
            (base/"configs").mkdir(parents=True)
            profiles=copy.deepcopy(m.LOCK["wlan_profiles_research"])
            settings=copy.deepcopy(m.LOCK["wlan_build"])
            for p in profiles:
                raw=("CONFIG_CNSS_"+p["profile"].upper()+" := y\n").encode()
                (base/p["config"]).write_bytes(raw)
                (base/p["alias"]).symlink_to(".")
                p["config_blob"]=oid(raw)
            for name,target in settings["links"].items():
                (base/target).mkdir()
                (base/name).symlink_to(target)
            raw=b"# synthetic common config\n"
            (base/"configs/default_defconfig").write_bytes(raw)
            settings["default_config_blob"]=oid(raw)
            self.assertEqual(len(m.verify_wlan_checkout(root,profiles,settings)),2)
            (base/"cmn").unlink()
            (base/"cmn").symlink_to(".")
            with self.assertRaisesRegex(ValueError,"sibling link"): m.verify_wlan_checkout(root,profiles,settings)
    def test_crc_fingerprint(self):
        self.assertEqual(m.crc_fingerprint({"b":2,"a":1}),m.crc_fingerprint({"a":1,"b":2}))
        self.assertNotEqual(m.crc_fingerprint({"a":1}),m.crc_fingerprint({"a":2}))
    def test_in_tree_lock(self):
        self.assertEqual({x["module_name"] for x in m.LOCK["in_tree_modules"]},{"xm_gamekey","leds_aw22xxx","synaptics_tcm_core_module","synaptics_tcm_spi","synaptics_tcm_reflash","xiaomi_touch","panel_event_notifier"})
        self.assertNotIn("gamekeys",{x["id"] for x in m.LOCK["modules"]})
    def test_driver_transform(self):
        import hashlib
        raw=b"old\n"
        edit={"blob":hashlib.sha1(b"blob 4\0"+raw).hexdigest(),"replacements":[["old","new"]]}
        self.assertEqual(m.transform_donor(raw,edit),b"new\n")
        with self.assertRaisesRegex(ValueError,"preimage"): m.transform_donor(b"bad\n",edit)
        edit["replacements"]=[["absent","new"]]
        with self.assertRaisesRegex(ValueError,"anchor"): m.transform_donor(raw,edit)
    def test_rmnet_private_flag_contract(self):
        import json
        lock=json.loads((m.ROOT/"reos/bsp/driver-fixes.json").read_text())
        e=next(e for e in lock["edits"] if e["path"].endswith("/rmnet_private.h"))
        new="".join(pair[1] for pair in e["replacements"])
        self.assertIn("#include <linux/if_link.h>",new)
        self.assertIn("#undef RMNET_FLAGS_INGRESS_MAP_CKSUMV5",new)
        self.assertIn("RMNET_FLAGS_INGRESS_MAP_CKSUMV5         BIT(5)",new)
        self.assertIn("RMNET_FLAGS_INGRESS_COALESCE            BIT(4)",new)
        self.assertIn("!= (1U << 4)",new)
    def test_wlan_ce_error_contract(self):
        import json
        lock=json.loads((m.ROOT/"reos/bsp/driver-fixes.json").read_text())
        e=lock["wlan_edits"][0]
        self.assertEqual(e["blob"],"8e5f3d15680cfd213dd9fe64daa5ed35059976f9")
        a,b=e["replacements"][0]
        self.assertIn("return QDF_STATUS_E_FAILURE;",b)
        self.assertLess(b.index("if (qdf_unlikely(!ce_hdl))"),b.index("qdf_spin_lock_bh"))
        self.assertIn("return A_ERROR;",e["replacements"][1][0])
        self.assertEqual(e["replacements"][1][1],"")
    def test_video_range_contract(self):
        import json
        lock=json.loads((m.ROOT/"reos/bsp/driver-fixes.json").read_text())
        e=next(e for e in lock["edits"] if e["path"].endswith("/msm_vidc_driver.c"))
        self.assertEqual(len(e["replacements"]),5)
        for before,after in e["replacements"]:
            self.assertEqual(before.replace("in_range","vidc_inclusive_range"),after)
        self.assertIn("(((min) <= (val)) && ((val) <= (max)))",e["replacements"][0][1])
    def test_import_dependencies(self):
        imports={"s":"strong","w":"weak","k":"strong","bad":"strong"}
        records={"s":1,"w":2,"k":3,"bad":9}
        exports={"s":{"owner":"drivers/x-y","crc":1},"w":{"owner":"other","crc":2},
                 "k":{"owner":"vmlinux","crc":3},"bad":{"owner":"wrong","crc":4}}
        self.assertEqual(m.import_dependencies(imports,records,exports),{"strong":{"x_y":["s"]},"weak":{"other":["w"]}})
    def graph_row(self,name,deps=(),passed=True):
        return {"metadata":{"name":name},"passed":passed,"sha256":"0"*64,
                "symbol_dependencies":{"strong":{d:["fixture"] for d in deps},"weak":{}}}
    def test_selected_graph(self):
        a,b=self.graph_row("a",["b","outside"]),self.graph_row("b")
        profiles=[{"profile":"qca6490","passed":True,"modules":[self.graph_row("wifi",["a"])]},
                  {"profile":"qca6750","passed":True,"modules":[self.graph_row("wifi",["b"])]}]
        r=m.selected_graph([a,b],[],profiles)
        self.assertEqual(r["scenarios"][0]["partial_order"],["b","a","wifi"])
        self.assertEqual(r["scenarios"][0]["providers_outside_screened_set"]["a"],["outside"])
        self.assertEqual(r["scenarios"][1]["direct_selected_edges"]["wifi"],["b"])
        self.assertFalse(r["full_partition_graph_verified"])
    def test_selected_cycle(self):
        r=m.selected_graph([self.graph_row("a",["b"]),self.graph_row("b",["a"])],[],[{"profile":"qca6490","passed":False}])
        self.assertFalse(r["scenarios"][0]["acyclic_selected_subgraph"])
        self.assertEqual(r["scenarios"][0]["cycle_or_cycle_dependent_nodes"],["a","b"])
    def test_selected_duplicate(self):
        with self.assertRaisesRegex(ValueError,"duplicate selected"):
            m.selected_graph([self.graph_row("a-b"),self.graph_row("a_b")],[],[{"profile":"qca6490","passed":False}])
    def test_failed_group_not_selected(self):
        r=m.selected_graph([self.graph_row("a",["b"]),self.graph_row("b",passed=False)],[],[{"profile":"qca6490","passed":False}])
        self.assertEqual(r["scenarios"][0]["screened_nodes"],1)
        self.assertEqual(r["scenarios"][0]["providers_outside_screened_set"]["a"],["b"])
    def test_touch_original_contract(self):
        rows=[x for x in m.LOCK["in_tree_modules"] if x["id"].startswith("touch_")]
        self.assertEqual(len(rows),3)
        self.assertEqual(sum(x["original_crc_count"] for x in rows),177)
        self.assertTrue(all(x["extra_required_config"]==["CONFIG_TOUCHSCREEN_SYNAPTICS_TCM_S3907=m"] for x in rows))
        core=next(x for x in rows if x["id"]=="touch_core")
        self.assertEqual(set(core["original_modinfo_depends"]),{"xiaomi_touch","synaptics_tcm_spi","panel_event_notifier"})
        self.assertTrue(any(f["path"].endswith("synaptics_tcm_touch.c") for f in core["extra_source_blobs"]))
    def test_touch_provider_chain(self):
        rows={x["module_name"]:x for x in m.LOCK["in_tree_modules"]}
        self.assertEqual(rows["xiaomi_touch"]["original_modinfo_depends"],["panel_event_notifier"])
        self.assertEqual(rows["panel_event_notifier"]["original_modinfo_depends"],[])
        self.assertTrue(set(rows["synaptics_tcm_core_module"]["original_modinfo_depends"])<=rows.keys())
        self.assertEqual(sum(rows[n]["original_crc_count"] for n in ("xiaomi_touch","panel_event_notifier")),36)
        for n in ("xiaomi_touch","panel_event_notifier"):
            self.assertEqual(rows[n]["original_metadata_partitions"],["vendor_boot","vendor_dlkm"])
            self.assertEqual(rows[n]["original_partition"],"vendor_dlkm")
    def test_wlan_bounded_large_output(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            name="qca_cld3_qca6490.ko"
            with (root/name).open("wb") as f: f.truncate(m.audit.MAX_MODULE+1)
            with self.assertRaisesRegex(ValueError,"output size"): m.module_outputs(root,[name])
            self.assertEqual(set(m.module_outputs(root,[name],large_wlan=name)),{name})
            with self.assertRaisesRegex(ValueError,"WLAN size exception"): m.module_outputs(root,[name],large_wlan="a.ko")
            with (root/name).open("wb") as f: f.truncate(m.WLAN_BUILD_MAX+1)
            with self.assertRaisesRegex(ValueError,"output size"): m.module_outputs(root,[name],large_wlan=name)
    def test_wlan_extra_module_limit(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            name="qca_cld3_qca6750.ko"
            (root/name).write_bytes(b"fixture")
            with (root/"extra.ko").open("wb") as f: f.truncate(m.audit.MAX_MODULE+1)
            with self.assertRaisesRegex(ValueError,"extra.ko bytes="): m.module_outputs(root,[name],large_wlan=name)
    def test_hfi_strict_range_contract(self):
        import json
        lock=json.loads((m.ROOT/"reos/bsp/driver-fixes.json").read_text())
        e=next(e for e in lock["edits"] if e["path"].endswith("/venus_hfi_response.c"))
        self.assertEqual(len(e["replacements"]),3)
        for before,after in e["replacements"]:
            self.assertEqual(before.replace("in_range","hfi_strict_range"),after)
        self.assertIn("(((range.begin) < (val)) && ((range.end) > (val)))",e["replacements"][0][1])
    def test_kernel_module_index(self):
        self.assertEqual(m.kernel_module_index(b"kernel/drivers/a-b.ko\nnet/c.ko\n"),
                         {"a_b":["drivers/a-b.ko"],"c":["net/c.ko"]})
        for bad in (b"../a.ko\n",b"/a.ko\n",b"drivers/a.o\n",b""):
            with self.assertRaises(ValueError): m.kernel_module_index(bad)
    def test_provider_closure_recursive(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            (root/"drivers").mkdir()
            (root/"modules.order").write_bytes(b"drivers/b.ko\ndrivers/c.ko\n")
            for n in ("b","c"): (root/("drivers/"+n+".ko")).write_bytes(n.encode())
            table=BASE+b"0x00000001\tb_symbol\tdrivers/b\tEXPORT_SYMBOL\t\n0x00000002\tc_symbol\tdrivers/c\tEXPORT_SYMBOL\t\n"
            a=self.graph_row("a",["b"])
            g=m.selected_graph([a],[],[{"profile":"qca6490","passed":False}])
            with patch.object(m,"screen",side_effect=lambda raw,*args: self.graph_row(raw.decode(),["c"] if raw==b"b" else [])):
                r=m.expand_provider_graph(g,root,table,"fixture")
            self.assertTrue(r["scenarios"][0]["strong_provider_closure_complete"])
            self.assertEqual(r["scenarios"][0]["partial_order"],["c","b","a"])
            self.assertEqual(r["scenarios"][0]["additional_providers_passed"],2)
            self.assertFalse(r["full_partition_graph_verified"])
    def test_provider_closure_ambiguous(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            (root/"modules.order").write_bytes(b"drivers/b.ko\nnet/b.ko\n")
            g=m.selected_graph([self.graph_row("a",["b"])],[],[{"profile":"qca6490","passed":False}])
            r=m.expand_provider_graph(g,root,BASE+b"0x00000001\tb_symbol\tdrivers/b\tEXPORT_SYMBOL\t\n","fixture")
            self.assertEqual(r["scenarios"][0]["failed_providers"],["b"])
            self.assertFalse(r["scenarios"][0]["strong_provider_closure_complete"])
if __name__=="__main__": unittest.main()
