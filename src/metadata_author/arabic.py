# SPDX-License-Identifier: Apache-2.0
"""Translate an Arabic field name or label into an English definition, with a word list and a few rules of grammar.

The words are written in Buckwalter letters, one Latin letter or sign for each Arabic letter, because this
repository holds Latin letters only. Every word must be known. One unknown word leaves the meaning empty.
"""
import re
from functools import lru_cache

# The 31 Arabic letters after folding, in Unicode order, and their Buckwalter signs.
_LETTERS = {code: sign for code, sign in zip(
    (0x621, 0x624, 0x626, 0x627, 0x628, *range(0x62A, 0x63B), *range(0x641, 0x649), 0x64A),
    "'&}AbtvjHxd*rzs$SDTZEgfqklmnhwy")}
# Spelling variants that writers mix: alef with hamza, alef maksura, teh marbuta and Persian letters.
_FOLD = {0x622: 0x627, 0x623: 0x627, 0x625: 0x627, 0x671: 0x627, 0x629: 0x647, 0x649: 0x64A, 0x6A9: 0x643,
         0x6CC: 0x64A, 0x6BE: 0x647, 0x6C1: 0x647}
_TO_SIGNS = {**_LETTERS, **{variant: _LETTERS[letter] for variant, letter in _FOLD.items()},
             **dict.fromkeys((*range(0x64B, 0x660), 0x640, 0x670, 0x200C, 0x200D, 0x200E, 0x200F)),
             **{0x660 + digit: str(digit) for digit in range(10)}}
_ARABIC = re.compile("[\u0621-\u064a]")
# A digit joined to a word is a number of its own, except in the short forms for square and cubic units.
_TOKEN = re.compile(r"(?<=\s)[-\u2013\u2014](?=\s)|\u2014|(?<![a-zA-Z'&}*$])k?m[23\u00b2\u00b3](?!\d)|[a-zA-Z'&}*$]+|\d+")


def _read(text):
    return {word: meaning.replace("_", " ") for word, meaning in (entry.split("=") for entry in text.split())}


# Nouns that take "the" after "of", then plurals and nouns of substance or action, which do not.
NOUNS = _read("""
    Asm=name rqm=number Edd=count nwE=type Snf=type kwd=code rmz=code tAryx=date wqt=time zmn=time mwEd=appointment
    HAlh=status wDE=status msAHh=area Twl=length ErD=width ArtfAE=height Emq=depth qTr=diameter Hjm=size wzn=weight
    sEh=capacity kmyh=quantity qymh=value sEr=price tklfh=cost klfh=cost mblg=amount rsm=fee myzAnyh=budget
    nsbh=percentage mEdl=rate mtwsT=average mjmwE=total AjmAly=total kvAfh=density srEh=speed qwh=strength
    drjh=grade mstwy=level mrHlh=phase mdh=duration ftrh=period bdAyh=start nhAyh=end wSf=description
    twSyf=description EnwAn=address mwqE=location mkAn=place mwDE=position AHdAvy=coordinate rAbT=link Swrh=photo
    mlf=file lwn=color $kl=shape sbb=reason hdf=goal ntyjh=result qrAr=decision mlAHZh=remark tElyq=comment
    tSnyf=classification f}h=category qsm=section wHdh=unit mjmwEh=group trtyb=order tslsl=sequence mSdr=source
    mrjE=reference Tryqh=method Aslwb=method wsylh=means AtjAh=direction msAfh=distance nTAq=zone Hd=boundary
    mnTqh=region mHAfZh=governorate mdynh=city qryh=village bldh=town bldyh=municipality AmAnh=municipality
    AmArh=emirate Hy=neighborhood DAHyh=suburb lwA'=district nAHyh=subdistrict mdyryh=directorate mrkz=center
    mxym=camp wlAyh=state dwlh=country Aqlym=region qArh=continent jzyrh=island $ArE=street Tryq=road msAr=route
    mmr=passage rSyf=sidewalk jsr=bridge nfq=tunnel tqATE=intersection dwAr=roundabout mydAn=square bwAbh=gate
    mdxl=entrance mxrj=exit mHTh=station mTAr=airport mynA'=port mrfA=harbor xT=line $bkh=network Anbwb=pipe
    mAswrh=pipe kAbl=cable Emwd=pole SmAm=valve mHbs=valve mDxh=pump xzAn=tank b}r=well byr=well Hfrh=pit
    mnhl=manhole grfh=room Hnfyh=tap EdAd=meter mHwl=transformer lwHh=panel qTEh=parcel ArD=land mxTT=plan blk=block
    blwk=block HwD=basin EqAr=property mbny=building mbnyy=building EmArh=building mnzl=house mskn=dwelling
    byt=house $qh=apartment fylA=villa brj=tower TAbq=floor dwr=floor swr=fence m$rwE=project Eqd=contract
    mnAqSh=tender rxSh=permit trxyS=license tSryH=permit Sk=deed wvyqh=document $hAdh=certificate sjl=register
    Tlb=request mEAmlh=transaction blAg=report $kwy=complaint mxAlfh=violation qDyh=case HAdv=accident
    HAdvh=incident jrymh=crime Hryq=fire zlzAl=earthquake xTr=hazard Drr=damage jhh=agency m&ssh=institution
    mwssh=institution mn$Ah=establishment $rkh=company mnZmh=organization jmEyh=association hy}h=authority
    wzArh=ministry AdArh=department mktb=office frE=branch ljnh=committee bnk=bank qTAE=sector mjAl=field
    n$AT=activity brnAmj=program xTh=plan mbAdrh=initiative xdmh=service fEAlyh=event mdrsh=school jAmEh=university
    klyh=college mEhd=institute rwDh=kindergarten Sf=grade mst$fy=hospital EyAdh=clinic Sydlyh=pharmacy mrD=disease
    lqAH=vaccine msjd=mosque jAmE=mosque mSly=prayer_room knysh=church mqbrh=cemetery Hdyqh=park mntzh=public_park
    mtnzh=public_park mlEb=sports_ground nAdy=club mktbh=library mtHf=museum msrH=theater fndq=hotel mTEm=restaurant
    swq=market mtjr=store mHl=shop mxzn=warehouse mstwdE=warehouse mSnE=factory wr$h=workshop mzrEh=farm Hql=field
    mslx=slaughterhouse mHkmh=court sjn=prison sd=dam nhr=river wAdy=valley bHyrh=lake bHr=sea sAHl=coast $AT}=beach
    jbl=mountain Sxr=rock $jrh=tree nbAt=plant mHSwl=crop HywAn=animal TA}r=bird smkh=fish mHmyh=reserve gAbh=forest
    sywl=flood bnd=item slEh=commodity mntj=product jhAz=device mEdh=equipment_item mrkbh=vehicle syArh=car
    HAflh=bus $AHnh=truck qTAr=train sfynh=ship TA}rh=aircraft rHlh=trip msH=survey AstbyAn=questionnaire
    zyArh=visit mhnh=occupation wZyfh=job mhmh=task dyn=religion lgh=language Emr=age jns=sex jnsyh=nationality
    hwyh=identity Asrh=household EA}lh=family frd=person $xS=person mwATn=citizen mAlk=owner SAHb=owner
    mstvmr=investor mstAjr=tenant mqAwl=contractor mhnds=engineer m$rf=supervisor mdyr=manager mft$=inspector
    mrAqb=observer mstxdm=user mwZf=employee Emyl=customer m$gl=operator mstfyd=beneficiary mdrs=teacher
    TAlb=student Tbyb=doctor mryD=patient zA}r=visitor sA}q=driver ms&wl=responsible_person ms}wl=responsible_person
    r}ys=head mwlwd=newborn mtwfy=deceased_person mSAb=injured_person hAtf=telephone tlyfwn=telephone
    jwAl=mobile_phone mwbAyl=mobile_phone fAks=fax ywm=day $hr=month snh=year EAm=year rbE=quarter AsbwE=week
    sAEh=hour dqyqh=minute vAnyh=second SlAHyh=validity m&$r=indicator mw$r=indicator mqyAs=measure mEyAr=criterion
    mHwr=axis EnSr=element mkwn=component AdAh=tool $EAr=logo Hmlh=campaign mqTE=segment wSlh=link Tbqh=layer
    xryTh=map xArTh=map lA}Hh=regulation qAnwn=law nZAm=system Emlh=currency rAtb=salary qrD=loan Drybh=tax
    msmy=title mrfq=facility mrtfE=height qsymh=plot Hw$=yard $ryHh=segment dfEh=payment AyrAd=revenue mSrwf=expense
    frSh=opportunity kAmyrA=camera A$Arh=signal lAfth=sign HAwyh=container mkb=landfill mrdm=landfill mdfn=landfill
    dwAm=working_hours ktlh=mass ktAbh=writing tjmE=community tEdAd=census nqTh=point nmT=pattern nb*h=summary
    TbyEh=nature sTH=surface m$trk=subscriber mg*y=feeder gTA'=cover myl=slope jhd=voltage A$trAk=subscription
    tkwyn=formation fAlq=fault mEdn=mineral EASfh=storm nwbh=shift mmtlk=property_item bwSh=inch mqr=headquarters
    k$k=kiosk HAjz=barrier syAj=fence mZlh=shelter krsy=chair AstrAHh=rest_house dywAn=office mjls=council
    nqAbh=union qbylh=tribe nbE=spring rml=sand qAEh=hall HmAm=bathroom mTbx=kitchen mSEd=elevator drj=staircase
    HzAm=belt mjry=stream $Eyb=valley mmtlkh=property_item
    mjAwr=adjacent_property jdwl=table tqryr=report AstmArh=form fAtwrh=invoice xTAb=letter mstnd=document
    rsAlh=message mwDwE=subject mTbq=manhole mSydh=trap k$Af=light_fixture zqAq=alley HArh=lane mm$y=walkway
    mxbz=bakery mTHn=mill mTbEh=printing_house mxtbr=laboratory mstwSf=clinic wjhh=destination
    wAjhh=frontage fnA'=courtyard sqf=ceiling $AxS=sign xzAnh=cabinet Hdv=event wAqEh=incident m$klh=problem
    Avr=impact tAvyr=impact Hl=solution AjrA'=procedure twSyh=recommendation AqtrAH=suggestion $rT=condition
    A$trAT=requirement fSl=classroom HSh=share shm=share nSyb=share mnHh=grant bTAqh=card m&hl=qualification
    mhArh=skill nxlh=palm_tree trEh=canal mSrf=drain qnAh=channel xndq=trench mrSd=observatory mElmh=teacher
    nAxb=voter mr$H=candidate Ast$Ary=consultant mwrd=supplier m$try=buyer bA}E=seller sAkn=resident $Agl=occupant
    mxAlf=violator mtbrE=donor mtTwE=volunteer tlmy*=pupil tlmy*h=pupil TAlbh=student zwj=husband zwjh=wife Tfl=child
    HA}z=holder rASd=observer fryq=team mHjr=quarry mnjm=mine m$tl=nursery_garden byArh=cesspit
    trn$=septic_pit mwdyl=model TrAz=model zAwyh=angle rtbh=rank mrtbh=rank mjmE=complex $yAxh=subdistrict
    Ezbh=hamlet njE=hamlet kfr=hamlet mqATEh=province EASmh=capital msbH=swimming_pool SAlh=hall
    dyr=monastery sfArh=embassy qnSlyh=consulate m&ss=founder slm=staircase $rfh=balcony krAj=garage mrAb=garage
    grD=purpose mlwv=pollutant ftHh=opening Alyh=mechanism Dyf=guest mbArAh=match qAEdh=base
    SAfrh=siren EAmwd=pole lwH=panel mEAlj=processor hwA}y=antenna HsAs=sensor mkbr=amplifier kArt=card
    $A$h=screen kbynh=cabinet kAbynh=cabinet mftAH=switch qATE=circuit_breaker mHrk=motor mwld=generator mrwHh=fan
    fltr=filter EwAmh=float Shryj=tanker mAx*=intake kwbry=bridge EbArh=culvert msrb=lane mnHdr=slope mTb=speed_bump
    mEml=laboratory mqrr=course sryr=bed EDw=member wzyr=minister mndwb=representative mstjyb=respondent
    bAHv=researcher mSmm=designer AstA*=professor EAml=worker jAr=neighbor DAbT=officer jdAr=wall
    HA}T=wall $bAk=window nAf*h=window bAb=door sAHh=yard qbw=basement m}*nh=minaret qbh=dome mgslh=laundry mqEd=seat
    mdrj=grandstand mDmAr=track HZyrh=barn wAHh=oasis mwqf=parking_area drAjh=bicycle mwAznh=budget mxSS=allocation
    ETA'=tender AtfAqyh=agreement AstrAtyjyh=strategy nmw*j=form s&Al=question jwAb=answer Eynh=sample qrA'h=reading
    TfAyh=fire_extinguisher mTfAh=fire_extinguisher thdyd=threat grAmh=fine mrswm=decree trqym=numbering yAfTh=sign
    Sndwq=box wjbh=meal mAkynh=machine Alh=machine Eyn=spring Anbwbh=pipe AmrAh=woman rjl=man mwsm=season ESr=era
    qrn=century ElAmh=mark Swt=sound rA}Hh=odor nqlh=load jwlh=round jlsh=session AjtmAE=meeting dwrh=cycle
    twSylh=connection mElm=feature
    bTAryh=battery mqhy=cafe jml=camel tHdy=challenge xASyh=characteristic $rx=crack t$qq=crack tfSyl=detail
    AHtyAj=need EA}q=obstacle mEwq=obstacle wjh=face SyAd=fisher mrmy=goal_post jz'=part rAkb=passenger $jyrh=shrub
    j*r=root sA}H=tourist msAfr=traveler lAj}=refugee nAzH=displaced_person ASAbh=injury tdxl=intervention
    Shyryj=tanker Hmwlh=load mnSh=platform wkAlh=agency slTh=authority $Ebh=division mhlh=deadline
    HArs=guard xfyr=guard smh=attribute mEAq=disabled_person mmrD=nurse Armlh=widow mTlqh=divorced_woman ytym=orphan
    mtqAEd=retired_person mstwrd=importer snd=bond HsAb=account HwAlh=transfer $yk=cheque
    qDA'=district
    *rAE=arm fywz=fuse brdwrh=curb rkn=corner DlE=side mjsm=sculpture glAf=cover mmvl=representative mzwd=provider
    krwky=site_sketch $Tfh=corner_cut
""")
PLURALS = _read("""
    nqAT=points AnmAT=patterns m$trkyn=subscribers mg*yAt=feeders mEAdn=minerals EwASf=storms qAEAt=halls
    qrArAt=decisions lwA}H=regulations qwAnyn=laws AnZmh=systems AdwAt=tools EnASr=elements TbqAt=layers xrA}T=maps
    wSlAt=links tqAryr=reports mrjEyAt=references AElAnAt=advertisements AHwAD=basins bwAbAt=gates mTArAt=airports
    mwAn}=ports jzr=islands jbAl=mountains bHAr=seas $wAT}=beaches bHyrAt=lakes Sxwr=rocks tjAr=traders
    SyAdyn=fishers mstvmryn=investors mqAwlyn=contractors mhndsyn=engineers mmrDyn=nurses AsmA'=names ArqAm=numbers
    AEdAd=counts AnwAE=types rmwz=codes AkwAd=codes twAryx=dates AwqAt=times sAEAt=hours HAlAt=cases msAHAt=areas
    ATwAl=lengths kmyAt=quantities qym=values AsEAr=prices tkAlyf=costs rswm=fees nsb=percentages mEdlAt=rates
    mstwyAt=levels mrAHl=phases byAnAt=data mElwmAt=information tfASyl=details AHdAvyAt=coordinates mwAqE=locations
    AmAkn=places rwAbT=links Swr=photos mlfAt=files AlwAn=colors AsbAb=reasons AhdAf=goals ntA}j=results
    mlAHZAt=remarks tElyqAt=comments f}At=categories AqsAm=sections wHdAt=units mjmwEAt=groups mSAdr=sources
    wsA}l=means Hdwd=boundaries mnATq=regions mHAfZAt=governorates mdn=cities qry=villages bldAt=towns
    bldyAt=municipalities AHyA'=neighborhoods mdyryAt=directorates mrAkz=centers mxymAt=camps dwl=countries
    $wArE=streets Trq=roads msArAt=routes mmrAt=passages jswr=bridges tqATEAt=intersections mwAqf=parking_spaces
    mHTAt=stations xTwT=lines $bkAt=networks AnAbyb=pipes AEmdh=poles mDxAt=pumps xzAnAt=tanks AbAr=wells grf=rooms
    qTE=parcels ArADy=lands mxTTAt=plans EqArAt=properties mbAny=buildings mnAzl=houses msAkn=dwellings bywt=houses
    $qq=apartments EmA}r=buildings TwAbq=floors AdwAr=floors m$AryE=projects Eqwd=contracts rxS=permits
    trAxyS=licenses wvA}q=documents TlbAt=requests blAgAt=reports $kAwy=complaints mxAlfAt=violations qDAyA=cases
    HwAdv=accidents jrA}m=crimes HrA}q=fires ADrAr=damages ASAbAt=injuries wfyAt=deaths mwAlyd=births wlAdAt=births
    jhAt=agencies m&ssAt=institutions mn$At=establishments $rkAt=companies mnZmAt=organizations jmEyAt=associations
    mkAtb=offices frwE=branches bnwk=banks qTAEAt=sectors mjAlAt=fields An$Th=activities brAmj=programs
    mbAdrAt=initiatives xdmAt=services fEAlyAt=events mdArs=schools jAmEAt=universities klyAt=colleges
    fSwl=classrooms Sfwf=grades mwAd=materials mst$fyAt=hospitals EyAdAt=clinics SydlyAt=pharmacies AmrAD=diseases
    msAjd=mosques jwAmE=mosques mqAbr=cemeteries HdA}q=parks mntzhAt=public_parks mlAEb=sports_grounds fnAdq=hotels
    mTAEm=restaurants AswAq=markets mHlAt=shops mSAnE=factories mzArE=farms Hqwl=fields sdwd=dams AnhAr=rivers
    Awdyh=valleys A$jAr=trees mHASyl=crops HywAnAt=animals gAbAt=forests bnwd=items slE=goods mntjAt=products
    Ajhzh=devices mEdAt=equipment mrkbAt=vehicles syArAt=cars HAflAt=buses $AHnAt=trucks sfn=ships rHlAt=trips
    zyArAt=visits wZA}f=jobs skAn=population Asr=households EA}lAt=families AfrAd=people A$xAS=people
    mwATnyn=citizens *kwr=males AnAv=females rjAl=men nsA'=women ATfAl=children $bAb=youth bnyn=boys bnAt=girls
    AzwAj=husbands zwjAt=wives EmAl=workers EAmlyn=workers mwZfyn=employees m$tglyn=employed_people
    m$tglwn=employed_people mstxdmyn=users mstfydyn=beneficiaries mdrsyn=teachers TlAb=students Tlbh=students
    tlAmy*=pupils ATbA'=doctors mrDy=patients mSAbyn=injured_people zwAr=visitors rkAb=passengers msAfryn=travelers
    mSlyn=worshippers sEwdyyn=Saudis qTryyn=Qatari_men qTryAt=Qatari_women nAzHyn=displaced_people lAj}yn=refugees
    HA}zyn=holders AyAm=days $hwr=months A$hr=months snwAt=years AEwAm=years m&$rAt=indicators mEAyyr=criteria
    mkwnAt=components nfAyAt=waste mxlfAt=waste AyrAdAt=revenues nfqAt=expenditures mSrwfAt=expenses AmwAl=funds
    wArdAt=imports SAdrAt=exports mrAfq=facilities mEAlm=landmarks lwHAt=signs A$trATAt=requirements $rwT=conditions
    AHtyAjAt=needs gAzAt=gases AmTAr=rainfall HAwyAt=containers kAmyrAt=cameras mqAEd=seats AbwAb=doors
    nwAf*=windows mdAxl=entrances mxArj=exits HDAnAt=nurseries tjmEAt=communities xSA}S=characteristics
    ms&wlyn=officials dqA}q=minutes AmtAr=meters ltrAt=liters mElmyn=teachers mElmwn=teachers TAlbAt=female_students
    AdAryyn=administrators AdArywn=administrators nAxbyn=voters mr$Hyn=candidates wklA'=deputies AEDA'=members
    AjAnb=foreigners swryyn=Syrians EmAnyyn=Omanis Ardnyyn=Jordanians mSryyn=Egyptians sEwdyAt=Saudi_women
    mHAbs=valves mwAsyr=pipes k$AfAt=light_fixtures HArAt=lanes mxtbrAt=laboratories
    mstwSfAt=clinics mstlzmAt=supplies lwAzm=supplies AbEAd=dimensions mwAEyd=appointments mstndAt=documents
    xTAbAt=letters fwAtyr=invoices qrwD=loans bTAqAt=cards mhArAt=skills m&hlAt=qualifications mwA$y=livestock
    AbqAr=cattle AgnAm=sheep mAEz=goats Abl=camels dwAjn=poultry nxyl=palm_trees trE=canals mSArf=drains
    wqA}E=incidents m$Akl=problems m$klAt=problems mxATr=hazards Hlwl=solutions AjrA'At=procedures
    twSyAt=recommendations AqtrAHAt=suggestions ASnAf=classes HSS=shares mnH=grants AETAl=faults mrAt=times
    wjhAt=destinations AtjAhAt=directions HmAmAt=bathrooms wAjhAt=frontages mbAn=buildings
    ArAD=lands AstxdAmAt=uses AstEmAlAt=uses txSSAt=specializations mqrrAt=courses mEAhd=institutes mktbAt=libraries
    mxAbz=bakeries AnfAq=tunnels EmlyAt=operations
    ftHAt=openings AqTAr=diameters mlwvAt=pollutants Dywf=guests mbAryAt=matches AwqAf=endowments mHddAt=constraints
    mEwqAt=obstacles
    SAfrAt=sirens AlwAH=panels hwA}yAt=antennas HsAsAt=sensors $A$At=screens xzA}n=cabinets mfAtyH=switches
    mHrkAt=motors mwldAt=generators mrAwH=fans fywzAt=fuses bTAryAt=batteries twSylAt=connections tmdydAt=connections
    qnwAt=channels EbArAt=culverts ArSfh=sidewalks msArb=lanes mTbAt=speed_bumps AswAr=walls mEAml=laboratories
    wr$=workshops $hAdAt=certificates ljAn=committees hy}At=authorities bAHvyn=researchers fnyyn=technicians
    jyrAn=neighbors jdrAn=walls HwA}T=walls Asqf=ceilings ArDyAt=floors $bAbyk=windows sAHAt=yards
    mSlyAt=prayer_rooms knA}s=churches mdrjAt=grandstands $jyrAt=shrubs j*wr=roots mHmyAt=reserves mbAlg=amounts
    DrA}b=taxes mSAryf=expenses ETA'At=tenders mnAqSAt=tenders m$rwEAt=projects mhAm=tasks xTT=plans sjlAt=registers
    nmA*j=forms As}lh=questions EynAt=samples qrA'At=readings qyAsAt=measurements EdAdAt=meters
    TfAyAt=fire_extinguishers ATfA}yAt=fire_extinguishers thdydAt=threats t$qqAt=cracks An*ArAt=warnings
    tnbyhAt=warnings grAmAt=fines mwAfqAt=approvals tSAryH=permits lAftAt=signs wjbAt=meals AlAt=machines
    mAkynAt=machines mTAbx=kitchens mstwdEAt=warehouses mxAzn=storerooms ynAbyE=springs Eywn=springs kAblAt=cables
    AbrAj=towers mwAsm=seasons AsAbyE=weeks ElAmAt=marks A$kAl=shapes nqlAt=loads jwlAt=rounds jlsAt=sessions
    AjtmAEAt=meetings dwrAt=cycles mmtlkAt=properties ASwl=assets AjzA'=parts mwArd=resources Awjh=faces
    mtzwjyn=married_people EzAb=single_people mtAjr=shops mqAhy=cafes ADAfAt=additions mfqwdAt=losses HyAzAt=holdings
    tHsynAt=improvements EwA}q=barriers tHdyAt=challenges tdxlAt=interventions AwlwyAt=priorities
    EnAwyn=addresses AtfAqyAt=agreements Azqh=alleys zwAyA=angles mHAwr=axes HZA}r=barns qwAEd=bases AHzmh=belts
    drAjAt=bicycles Tywr=birds blwkAt=blocks SnAdyq=boxes myzAnyAt=budgets mwAznAt=budgets HmlAt=campaigns
    EwASm=capitals qrwn=centuries byArAt=cesspits krAsy=chairs qwATE=circuit_breakers Andyh=clubs swAHl=coasts
    mjmEAt=complexes Ast$Aryyn=consultants qArAt=continents mjAls=councils mHAkm=courts AgTyh=covers EmlAt=currencies
    EmlA'=customers mrAsym=decrees Skwk=deeds kvAfAt=densities AEmAq=depths msAfAt=distances qbAb=domes
    sA}qyn=drivers ftrAt=periods mdd=durations zlAzl=earthquakes mSAEd=elevators sfArAt=embassies AmArAt=emirates
    Asyjh=fences mr$HAt=filters AsmAk=fish fyDAnAt=floods ArtfAEAt=heights mnAf*=outlets Ak$Ak=kiosks mkbAt=landfills
    mdAfn=landfills lgAt=languages $EArAt=logos mdrA'=managers mnAhl=manholes rsA}l=messages mTAHn=mills
    mA*n=minarets mnAjm=mines wzArAt=ministries wzrA'=ministers hwAtf=telephones mtAHf=museums wAHAt=oases
    mrAqbyn=observers mft$yn=inspectors mlAk=owners dfEAt=payments nbAtAt=plants qsA}m=plots sjwn=prisons
    mEAljAt=processors mHAjr=quarries mmvlyn=representatives mTAlb=requests mstjybyn=respondents dwArAt=roundabouts
    rwAtb=salaries bA}Eyn=sellers mlAj}=shelters m$Atl=plant_nurseries A$ArAt=signals AHjAm=sizes msAlx=slaughterhouses mnHdrAt=slopes
    ASwAt=sounds myAdyn=squares A$trAkAt=subscriptions DwAHy=suburbs m$rfyn=supervisors mwrdyn=suppliers
    AsTH=surfaces msAbH=swimming_pools jdAwl=tables ShAryj=tankers frq=teams mstAjryn=tenants msArH=theaters
    qTArAt=trains mEAmlAt=transactions mHwlAt=transformers mSA}d=traps xnAdq=trenches qbA}l=tribes fll=villas
    mtTwEyn=volunteers AwzAn=weights AEmAl=works lqAHAt=vaccines m$tryAt=purchases mbyEAt=sales rwA}H=odors
    $wAgr=vacancies mzwdyn=providers $rkA'=partners
    ArAml=widows AytAm=orphans mTlqAt=divorced_women mtqAEdyn=retired_people mEAqyn=disabled_people smAt=attributes
    mrAjE=references qwA}m=lists rwDAt=kindergartens mnETfAt=bends
    $rfAt=balconies A*rE=arms ADlAE=sides ArkAn=corners brdwrAt=curbs mrfqAt=attachments mZlAt=canopies
    mjsmAt=sculptures nwAfyr=fountains mqATE=segments
""")
UNCOUNTED = _read("""
    TAqh=energy Eml=work An$A'=construction bnA'=construction tnfy*=implementation tsjyl=registration ASdAr=issue
    AnthA'=expiry AstlAm=receipt tslym=delivery tHdyv=update tEdyl=modification ADAfh=addition AdxAl=entry
    mEAynh=inspection tfty$=inspection fHS=inspection tqyym=evaluation qyAs=measurement mrAqbh=monitoring
    SyAnh=maintenance t$gyl=operation trkyb=installation AzAlh=removal hdm=demolition trmym=restoration
    tTwyr=development txTyT=planning tSmym=design A$rAf=supervision tmwyl=financing AstvmAr=investment AstxdAm=use
    AstEmAl=use A$gAl=occupancy mlkyh=ownership mlk=ownership HyAzh=tenure AyjAr=rent byE=sale $rA'=purchase
    tqdym=submission AEtmAd=approval mwAfqh=approval AtSAl=contact twASl=contact dEm=support tdryb=training
    tElym=education SHh=health rEAyh=care AskAn=housing AywA'=shelter skn=housing nql=transport mwASlAt=transport
    mrwr=traffic syAHh=tourism zrAEh=agriculture ry=irrigation SnAEh=industry tjArh=trade AqtSAd=economy
    by}h=environment mnAx=climate Tqs=weather hwA'=air mA'=water myAh=water khrbA'=electricity wqwd=fuel gAz=gas
    nfT=oil zyt=oil tSryf=drainage rSf=paving AnArh=lighting ADA'h=lighting Antrnt=internet
    AtSAlAt=telecommunications bryd=mail Amn=security $rTh=police slAmh=safety TwAr}=emergency dfAE=defense
    AsEAf=ambulance trbh=soil mlwHh=salinity HrArh=temperature rTwbh=humidity ryAH=wind DgT=pressure DwDA'=noise
    tlwv=pollution AnjAz=completion tqdm=progress AktmAl=completion tgTyh=coverage jwdh=quality kfA'h=efficiency
    Ahmyh=importance Awlwyh=priority xTwrh=severity rDA=satisfaction wSwl=access twfr=availability wjwd=presence
    AsthlAk=consumption AntAj=production nmw=growth tgyr=change tgyyr=change twzyE=distribution dxl=income
    fqr=poverty bTAlh=unemployment EmAlh=labor zwAj=marriage TlAq=divorce wlAdh=birth wfAh=death mylAd=birth
    AEAqh=disability tdxyn=smoking Enf=violence nzwH=displacement drAsh=study bHv=research txSS=specialization
    xbrh=experience vqAfh=culture ryADh=sport trfyh=recreation trAv=heritage AvAr=antiquities EdAlh=justice
    m$y=walking Hfr=excavation xrsAnh=concrete Hdyd=iron x$b=wood Asmnt=cement dm=blood tbg=tobacco g*A'=food
    Ag*yh=food $rb=drinking tbryd=cooling mEAljh=treatment tdfq=flow mnswb=level AstqrAr=stability tnZym=regulation
    tAmyn=insurance DmAn=warranty sdAd=payment dfE=payment Hjz=booking bd'=start AnTlAq=departure AqlAE=takeoff
    hbwT=landing frz=sorting Dm=merging tjz}h=subdivision ArtdAd=setback tsmyh=naming mHtwy=content
    tHqq=verification tAkd=verification tswyq=marketing AElAn=advertisement AEAlh=dependency tqAEd=retirement
    tEwyD=compensation AstqdAm=recruitment tSdyr=export AstyrAd=import HmAyh=protection EnAyh=care *rwh=peak
    qdrh=power tEb}h=filling $Hn=shipping twSyl=delivery tjmyE=collection txzyn=storage tHlyh=desalination
    tnqyh=purification Dx=pumping tsrb=leakage tAkl=erosion tSHr=desertification rEy=grazing Syd=fishing
    tEdyn=mining AstyTAn=settlement tnmyh=development rqAbh=oversight twZyf=employment HDwr=attendance gyAb=absence
    Edm=lack njAH=success rswb=failure txrj=graduation trmyz=coding
    tAjyr=lease AglAq=closure AsnAd=award AfttAH=opening tAsys=establishment tSnyE=manufacture t$yyd=construction
    rSd=monitoring k$f=inspection tHlyl=analysis mEAyrh=calibration tEbyd=paving sflth=paving AyqAf=suspension
    *bH=slaughter txSyS=allocation tSdyq=certification tr$yH=nomination tEyyn=appointment AstjAbh=response
    mgAdrh=departure dxwl=entry xrwj=exit AntZAr=waiting tvbyt=installation tjhyz=fitting_out tAhyl=rehabilitation
    tHsyn=improvement twsEh=extension AnHdAr=slope nZAfh=cleanliness thwyh=ventilation tkyyf=air_conditioning
    sbAkh=plumbing njArh=carpentry xyATh=sewing AElAm=media mkAfHh=control An*Ar=warning m$Arkh=participation
    tEAwn=cooperation tmryD=nursing ElAj=treatment Srf=drainage Asflt=asphalt AfrAz=subdivision tjAwz=encroachment
    AEtrAD=objection AEtrAf=recognition AltzAm=compliance mtAbEh=follow-up tdqyq=audit mrAjEh=review mTr=rain
    AmtlAk=ownership EmrAn=urban_area AstyEAb=capacity
    djAj=chickens msAEdh=assistance ms}wlyh=responsibility ms&wlyh=responsibility HSwl=receipt AqtrAD=borrowing
    EA}dyh=ownership AstfAdh=benefit
    AstglAl=use tmlk=ownership tqsym=subdivision twqyE=signature rdm=backfill dhAn=paint qSArh=plaster
    t$jyr=tree_planting tdwyr=recycling HSAd=harvest HrAjh=forestry DyAfh=hospitality AxlA'=evacuation mHrwqAt=fuel
    bnzyn=gasoline dyzl=diesel swlAr=diesel fHm=coal mAzwt=heavy_fuel_oil qlwyh=alkalinity HmwDh=acidity
    EkArh=turbidity Esr=hardness SlAbh=hardness lzwjh=viscosity lywnh=plasticity qwAm=texture xSwbh=fertility
    HSy=gravel jbs=gypsum jyr=lime Tyn=clay Tmy=silt zjAj=glass blAstyk=plastic nHAs=copper znk=zinc rSAS=lead
    klwr=chlorine klwryd=chloride ntrAt=nitrate kbrytAt=sulfate kAlsywm=calcium mgnysywm=magnesium Swdywm=sodium
    bwtAsywm=potassium trdd=frequency tyAr=current smAd=fertilizer Elf=fodder E$b=grass Asmdh=fertilizer
    AvAv=furniture twHd=autism dqh=accuracy wDwH=clarity twAzn=balance AtzAn=balance mHA*Ah=alignment tAxyr=delay
    twqf=stoppage tE*r=impossibility mTAbqh=conformity AHAlh=referral H*f=deletion tjdyd=renewal AlgA'=cancellation
    twryd=supply fk=dismantling AstbdAl=replacement ASlAH=repair AstSlAH=reclamation tEmyr=development tqdyr=estimate
    mHAkAh=simulation smAkh=thickness smk=thickness vxAnh=thickness brwz=projection AnxfAD=depression
    twTyn=localization
    AdA'=performance fAElyh=effectiveness mrwnh=resilience mlA'mh=suitability AnbEAv=emission AhtzAz=vibration
    tbxr=evaporation hTwl=precipitation jryAn=runoff fAqd=loss trsyb=sedimentation tEryh=erosion jfAf=drought
    nzE=expropriation tjmyl=beautification tblyT=tiling t$Tyb=finishing Ezl=insulation wqAyh=prevention
    tTEym=vaccination tg*yh=nutrition rDAEh=breastfeeding Hml=load qmH=wheat $Eyr=barley *rh=maize Arz=rice
    qTn=cotton zytwn=olives Enb=grapes xDAr=vegetables fAkhh=fruit fwAkh=fruit Hbwb=grains lHwm=meat AlbAn=dairy
    byD=eggs
    bnAyh=building ATfA'=firefighting AnqA*=rescue Edl=justice AHSA'=statistics AHSA'At=statistics
    AstbEAd=exclusion AstHwA*=acquisition AqtnA'=acquisition trsyh=award tEAqd=contracting kfAlh=guarantee
    Ar$fh=archiving rqmnh=digitization tSwyr=imaging TbAEh=printing n$r=publication
    zrE=planting AnsyAb=flow sryAn=flow tA$yr=marking tdAxl=overlap
""")
ADJECTIVES = _read("""
    AmAmy=front AmAmyh=front xlfy=rear xlfyh=rear jAnby=side jAnbyh=side dAxly=internal dAxlyh=internal
    xArjy=external xArjyh=external tfSyly=detailed tfSylyh=detailed jywlwjy=geological jywlwjyh=geological
    TbwgrAfy=topographic TbwgrAfyh=topographic mEtmd=approved mEtmdh=approved mrxS=licensed mrxSh=licensed
    mEbd=paved mEbdh=paved trAby=unpaved trAbyh=unpaved mzdwj=dual mzdwjh=dual xDrA'=green bldy=municipal
    mrwry=traffic mrwryh=traffic tnZymy=regulatory tnZymyh=regulatory txTyTy=planning txTyTyh=planning
    AslAmy=Islamic AslAmyh=Islamic rsmy=official rsmyh=official ydwy=manual ydwyh=manual r}ysy=main r}ysyh=main
    frEy=secondary frEyh=secondary sAbq=previous sAbqh=previous qdym=old qdymh=old jdyd=new jdydh=new Awl=first
    Awly=first vAny=second vAlv=third rAbE=fourth xAms=fifth sAds=sixth Axyr=last Axyrh=last nhA}y=final
    nhA}yh=final qA}m=existing qA}mh=existing mqtrH=proposed mqtrHh=proposed mxTTh=planned mTlwb=required
    mTlwbh=required msthdf=target msthdfh=target mnf*h=implementing mktmlh=completed EAmh=public xAS=private
    xASh=private Hkwmy=government Hkwmyh=government Ahly=private Ahlyh=private mHly=local mHlyh=local wTny=national
    wTnyh=national dwly=international dwlyh=international AdAry=administrative AdAryh=administrative
    skny=residential sknyh=residential tjAry=commercial tjAryh=commercial SnAEy=industrial SnAEyh=industrial
    zrAEy=agricultural zrAEyh=agricultural tElymy=educational tElymyh=educational SHy=health SHyh=health Tby=medical
    Tbyh=medical dyny=religious dynyh=religious syAHy=tourist syAHyh=tourist vqAfy=cultural vqAfyh=cultural
    ryADy=sports ryADyh=sports AjtmAEy=social AjtmAEyh=social AqtSAdy=economic AqtSAdyh=economic by}y=environmental
    by}yh=environmental mAly=financial mAlyh=financial qAnwny=legal qAnwnyh=legal fny=technical fnyh=technical
    hndsy=engineering hndsyh=engineering skAny=population skAnyh=population EmrAny=urban EmrAnyh=urban HDry=urban
    HDryh=urban ryfy=rural ryfyh=rural jgrAfy=geographic jgrAfyh=geographic mkAny=spatial mkAnyh=spatial
    tAryxy=historic tAryxyh=historic Avry=archaeological Avryh=archaeological TbyEy=natural TbyEyh=natural
    bHry=marine bHryh=marine sAHly=coastal sAHlyh=coastal mdny=civil mdnyh=civil Amny=security Amnyh=security
    wZyfy=job wZyfyh=job mhny=vocational mhnyh=vocational AkAdymy=academic AkAdymyh=academic jAmEy=university
    jAmEyh=university drAsy=school drAsyh=school vAnwy=secondary vAnwyh=secondary AbtdA}y=primary AbtdA}yh=primary
    mtwsTh=intermediate khrbA}y=electrical khrbA}yh=electrical Alktrwny=electronic Alktrwnyh=electronic
    hAtfy=telephone Erby=Arabic Erbyh=Arabic Anjlyzy=English Anjlyzyh=English sEwdy=Saudi sEwdyh=Saudi qTry=Qatari
    qTryh=Qatari Emry=age Emryh=age zmny=time zmnyh=time mnAxy=climate mnAxyh=climate jwfyh=ground sTHy=surface
    sTHyh=surface mzrwEh=cultivated mzrwE=cultivated mstxdmh=used mAlkh=owning m$glh=operating m$rfh=supervising
    ms&wlh=responsible ms}wlh=responsible mxtSh=responsible mmwlh=funding mAnHh=donor mEnyh=relevant
    tAbEh=affiliated msjlh=registered m$gwlh=occupied $Agrh=vacant mftwHh=open mglqh=closed mnzlyh=household
    mnzly=household EA}ly=family mA}y=water mA}yh=water tA$yry=indicative bdyl=alternative bdylh=alternative
    ADAfy=additional ADAfyh=additional m&qt=temporary m&qth=temporary dA}m=permanent dA}mh=permanent
    tEryfy=identification tEryfyh=identification tslsly=serial mmyz=unique mwHd=unified mxtSr=short kAml=full
    kAmlh=full AsAsy=basic AsAsyh=basic EAmlh=working tHtyh=underground Slbh=solid TAzjh=fresh Ar$Adyh=guide
    AstvmAry=investment AstvmAryh=investment AntAjyh=production t$gylyh=operating xdmyh=service xdmy=service
    Elwy=upper sfly=lower $mAly=northern $mAlyh=northern jnwby=southern jnwbyh=southern $rqy=eastern $rqyh=eastern
    grby=western grbyh=western Axry=other Axr=other
    mtAH=available mtAHh=available mtwfr=available mtwfrh=available xAly=vacant xAlyh=vacant $Agr=vacant
    mstgl=occupied mstglh=used mtSl=connected mtSlh=connected mvmr=fruit-bearing mvmrh=fruit-bearing
    An$A}y=structural An$A}yh=structural EqAry=real_estate EqAryh=real_estate mg*yh=feeding AstyEAbyh=holding
    AyjAryh=rental AyjAry=rental kymyA}y=chemical kymyA}yh=chemical kymAwyh=chemical Dryby=tax Drybyh=tax bnky=bank
    bnkyh=bank dftryh=book mbA$r=direct mbA$rh=direct mjAwrh=adjacent mHddh=specified mHdd=specified mzmn=chronic
    mzmnh=chronic mlwn=colored mkyf=air-conditioned mkyfh=air-conditioned mEmAry=architectural mEmAryh=architectural
    tnmwy=development tnmwyh=development wzAry=ministerial b$ry=human b$ryh=human sA}lh=liquid gAzyh=gaseous
    xTrh=hazardous xTyrh=hazardous Hdyv=modern Hdyvh=modern tqlydy=traditional $Eby=traditional hjry=Hijri
    mylAdy=Gregorian msthlkh=consumed msthlk=consumed mnSrf=spent mnqDyh=elapsed mxdwmh=served mrwyh=irrigated
    bElyh=rain-fed r}ysh=main kbyr=large kbyrh=large Sgyr=small Sgyrh=small ArDy=ground ArDyh=ground m$trkh=shared
    m&jr=rented mstAjrh=rented vnA}y=dual mqAbl=opposite mtqATE=intersecting kylwmtryh=kilometer msAHy=survey
    qrwy=village trAvy=heritage trAvyh=heritage Elmy=scientific Elmyh=scientific xyry=charitable xyryh=charitable
    tEAwny=cooperative tEAwnyh=cooperative Hrfy=craft
    lAHm=broiler byAD=laying m$ydh=built mHyTh=surrounding vAbt=fixed mtHrk=moving mDA'=lit mntZm=regular
    mntZmh=regular m&jl=postponed mnjz=completed mnjzh=completed jAry=ongoing jAryh=ongoing mtwqf=stopped
    mtEvr=stalled mtEvrh=stalled mhjwr=abandoned mhjwrh=abandoned
    $msy=solar $msyh=solar xrsAny=concrete xrsAnyh=concrete mEdny=metal mEdnyh=metal x$by=wooden x$byh=wooden
    Hjry=stone Hjryh=stone Tyny=mud Tynyh=mud fyzyA}y=physical fyzyA}yh=physical bywlwjy=biological
    bywlwjyh=biological EDwy=organic EDwyh=organic g*A}y=food g*A}yh=food nbAty=plant nbAtyh=plant HywAny=animal
    HywAnyh=animal smky=fish smkyh=fish jbly=mountain jblyh=mountain SHrAwy=desert SHrAwyh=desert hykly=structural
    hyklyh=structural mykAnyky=mechanical mykAnykyh=mechanical rqmy=digital rqmyh=digital *ky=smart *kyh=smart
    lAslky=wireless lAslkyh=wireless tqny=technical tqnyh=technical mHAsby=accounting mHAsbyh=accounting
    trfyhy=recreational trfyhyh=recreational ElAjy=treatment ElAjyh=treatment wqA}y=preventive wqA}yh=preventive
    nsA}y=women's nsA}yh=women's rjAly=men's rjAlyh=men's $xSy=personal $xSyh=personal EA}lyh=family mjtmEy=community
    mjtmEyh=community Ajnby=foreign Ajnbyh=foreign EmAny=Omani EmAnyh=Omani kwyty=Kuwaiti kwytyh=Kuwaiti
    kwytyyn=Kuwaiti lbnAny=Lebanese lbnAnyh=Lebanese lbnAnyyn=Lebanese mSry=Egyptian mSryh=Egyptian Ardny=Jordanian
    Ardnyh=Jordanian swry=Syrian swryh=Syrian flsTyny=Palestinian flsTynyh=Palestinian flsTynyyn=Palestinian
    ErAqy=Iraqi ErAqyh=Iraqi ErAqyyn=Iraqi Amryky=American Amrykyh=American ymny=Yemeni ymnyh=Yemeni mrkzy=central
    mrkzyh=central Elwyh=upper sflyh=lower Afqy=horizontal Afqyh=horizontal rAsy=vertical rAsyh=vertical
    Emwdy=vertical Emwdyh=vertical jwy=air jwyh=air bry=land bryh=land AsbwEyh=weekly rbEy=quarterly mwsmyh=seasonal
    sAbqA=previous qAdm=next qAdmh=next lAHq=later lAHqh=later Awlyh=initial AEdAdy=preparatory AEdAdyh=preparatory
    AxtyAry=optional AHtyATy=reserve AHtyATyh=reserve mfqwd=missing mfqwdh=missing tAlf=damaged tAlfh=damaged
    mtDrr=damaged mtDrrh=damaged mdmr=destroyed mdmrh=destroyed jz}y=partial jz}yh=partial Hqyqy=actual Hqyqyh=actual
    AftrADy=default AftrADyh=default nZry=theoretical mqdr=estimated mqdrh=estimated mqAsh=measured mHswb=calculated
    mHswbh=calculated msjl=registered mglq=closed mftwH=open m$gwl=occupied m&jrh=leased mmlwk=owned mmlwkh=owned
    SAlH=suitable SAlHh=suitable mlwvh=polluted Slb=solid sA}l=liquid gAzy=gaseous mntjh=produced mxSSh=allocated
    mwqwf=suspended mwqwfh=suspended mHyT=surrounding Hywy=vital Hywyh=vital AstrAtyjy=strategic t$gyly=operating
    AntAjy=productive mrjEy=reference mrjEyh=reference mEyAry=standard mEyAryh=standard dAEm=supporting
    dAEmh=supporting mwrdh=supplying khrwmA}yh=hydroelectric mtrAkm=cumulative mtrAkmh=cumulative trAkmy=cumulative
    trAkmyh=cumulative mtEdd=multiple mtEddh=multiple *hnyh=intellectual smEyh=hearing bSryh=visual bSry=visual
    Hrkyh=mobility qblyh=tribal mwHdh=unified mmyzh=unique fryd=unique frydh=unique mnfSl=separate mnfSlh=separate
    mstql=independent mstqlh=independent mslH=reinforced mslHh=reinforced mdrsy=school mdrsyh=school dfAEy=defensive
    AstyEAby=capacity tHty=underground tslslyh=serial tqlydyh=traditional vAbth=fixed vAlvh=third jwfy=underground
    Hrfyh=handicraft xTyr=severe rAbEh=fourth sAdsh=sixth $Ebyh=popular qrwyh=village kymAwy=chemical mAnH=donor
    mtHrkh=moving mtqATEh=intersecting mtwqfh=stopped m&jlh=postponed mxtSrh=short mxtS=competent mDA'h=lit
    mEny=concerned mktml=completed mlwnh=colored mnSrfh=spent hAtfyh=telephone hjryh=Hijri mylAdyh=Gregorian
    wzAryh=ministerial nqdy=cash nqdyh=cash mSrfy=bank jmrky=customs jmrkyh=customs Eskry=military Eskryh=military
    mrwy=irrigated mtdhwr=degraded mtdhwrh=degraded mrSwf=paved mrSwfh=paved sryE=fast sryEh=fast Aqlymy=regional
    Aqlymyh=regional EryD=wide Dyq=narrow Emyq=deep Emyqh=deep DHl=shallow DHlh=shallow EAly=high EAlyh=high
    mnxfD=low mnxfDh=low qSyr=short qSyrh=short Twyl=long Twylh=long vqyl=heavy vqylh=heavy xfyf=light xfyfh=light
    Aymn=right Aysr=left ysry=left AyjAby=positive AyjAbyh=positive slby=negative slbyh=negative nAjH=successful
    mrfwD=rejected mrfwDh=rejected mlgy=cancelled mlgyh=cancelled mnthy=expired mnthyh=expired sAry=valid sAryh=valid
    n$T=active n$Th=active fEAl=active fEAlh=active xAml=inactive mETl=out-of-service mETlh=out-of-service
    mnzwE=expropriated mnzwEh=expropriated m&kd=confirmed m&kdh=confirmed
    tEAqdy=contractual tEAqdyh=contractual mrtbT=related mrtbTh=related mnqwl=transferred mnqwlh=transferred
    mtqTE=intermittent mtqTEh=intermittent mdfwE=paid mdfwEh=paid gAlb=dominant sA}d=prevailing sA}dh=prevailing
    mr}y=visible mr}yh=visible
    mqAs=measured
""")
MEASURES = _read("""
    kly=total AjmAlyh=total HAly=current HAlyh=current tqryby=approximate tqrybyh=approximate tqdyry=estimated
    tqdyryh=estimated snwy=annual snwyh=annual $hry=monthly $hryh=monthly ywmy=daily ywmyh=daily fEly=actual
    fElyh=actual SAfy=net SAfyh=net mtwqE=expected mtwqEh=expected qSwy=maximum AqSy=maximum Adny=minimum
    mtbqy=remaining mtbqyh=remaining
    mbd}y=initial mbd}yh=initial mvbth=installed Asmyh=nominal Asmy=nominal AsbwEy=weekly mwsmy=seasonal
""")
PHRASES = {
    'nql mlkyh': ('ownership transfer', False),
    'kvAfh skAnyh EAmh': ('overall population density', False),
    'tjmE skAny': ('populated place', True),
    'AHjAm mrwryh': ('traffic volumes', False),
    'drjh Tryq': ('road class', True),
    'mwqf txSyS': ('allocation status', False),
    'nsbh bnA}yh': ('building coverage ratio', True),
    'bywt mHmyh': ('greenhouses', False),
    'byt mHmy': ('greenhouse', True),
    'HAlh rSd': ('monitoring status', False),
    'HAlh sjl': ('record status', False),
    'HAlh mTryh': ('rain event', True),
    'msTHAt bnA\'': ('building area', False),
    'msTHAt bnA\' mslH': ('reinforced building area', False),
    'mHTh TAqh': ('power station', True),
    'mrkz $rTh': ('police station', True),
    'mSdr Amn': ('safe source', True),
    'dwlh mn$A': ('country of origin', True),
    'myAh Srf mEAljh': ('treated wastewater', False),
    'myAh Srf': ('wastewater', False),
    'myAh Srf SHy': ('sewage', False),
    'bldyh frEyh': ('sub-municipality', True),
    'f}h frEyh': ('subcategory', True),
    'nwE frEy': ('subtype', True),
    'qTAE frEy': ('subsector', True),
    'nwE AjtmAEy': ('gender', False),
    'Edd Asrh': ('number of beds', False),
    'nwE mAdh': ('type of material', False),
    'sTH bHr': ('sea level', False),
    'ArtfAE En sTH bHr': ('elevation above sea level', False),
    'bld drAsh': ('country of study', True),
    'bld mylAd': ('country of birth', True),
    'xT kntwr': ('contour line', True),
    'Hrm jAmEy': ('university campus', True),
    'nqTh tfty$': ('checkpoint', True),
    'wHdh sknyh': ('housing unit', True),
    'wHdAt sknyh': ('housing units', False),
    'HsAb bnky': ('bank account', True),
    'Asm mstEAr': ('alias', True),
    'hy}h AdAryh': ('administrative board', True),
    'mjls bldy': ('municipal council', True),
    'mqdm xdmh': ('service provider', True),
    'mdyr EAm': ('general manager', True),
    'rb Asrh': ('head of the household', True),
    'tAryx tHdyv': ('date of the update', True),
    'rqm hwyh': ('identity number', True),
    'hwyh wTnyh': ('national identity', True),
    'rqm mdny': ('civil identity number', True),
    'sjl mdny': ('civil register', True),
    'sjl tjAry': ('commercial register', True),
    'rqm wTny': ('national identity number', True),
    'xT ErD': ('latitude', True),
    'dA}rh ErD': ('latitude', True),
    'dwA}r ErD': ('latitude', True),
    'xT Twl': ('longitude', True),
    'xTwT Twl': ('longitude', True),
    'Srf SHy': ('sewerage', False),
    'myAh $rb': ('drinking water', False),
    'myAh jwfyh': ('groundwater', False),
    'myAh AmTAr': ('rainwater', False),
    'myAh mEAljh': ('treated water', False),
    'AstxdAm ArD': ('land use', False),
    'AstxdAm ArADy': ('land use', False),
    'AstxdAmAt ArADy': ('land uses', False),
    'AstEmAl ArD': ('land use', False),
    'AstEmAlAt ArADy': ('land uses', False),
    'bryd Alktrwny': ('email address', True),
    'mwqE Alktrwny': ('website', True),
    'SfHh Alktrwnyh': ('web page', True),
    'rmz brydy': ('postal code', True),
    'Sndwq bryd': ('post office box', True),
    "rxSh bnA'": ('building permit', True),
    "tSryH bnA'": ('building permit', True),
    "nZAm bnA'": ('building regulation', True),
    'qTEh ArD': ('land parcel', True),
    'qTE ArADy': ('land parcels', False),
    'rqm qTEh': ('parcel number', True),
    'kvAfh skAnyh': ('population density', False),
    'nmw skAny': ('population growth', False),
    'Edd skAn': ('population', False),
    'tEdAd skAn': ('population', False),
    'HAlh AjtmAEyh': ('marital status', False),
    'HAlh zwAjyh': ('marital status', False),
    'mstwy tElymy': ('education level', False),
    'm&hl Elmy': ('academic qualification', True),
    'drjh HrArh': ('temperature', False),
    'drjh Elmyh': ('academic degree', True),
    'msmy wZyfy': ('job title', True),
    'qwy EAmlh': ('labor force', True),
    'qwh EAmlh': ('labor force', True),
    'wDE rAhn': ('existing condition', True),
    'ktlh EmrAnyh': ('built-up area', True),
    'nTAq EmrAny': ('urban growth boundary', True),
    'msAHh ArD': ('land area', False),
    "msAHh bnA'": ('building area', False),
    'msAHh mbny': ('building area', False),
    "msAHAt xDrA'": ('green areas', False),
    "msTHAt xDrA'": ('green areas', False),
    'bnyh tHtyh': ('infrastructure', False),
    'dfAE mdny': ('civil defense', False),
    'TAqh $msyh': ('solar energy', False),
    'TAqh khrbA}yh': ('electricity', False),
    'TAqh AstyEAbyh': ('capacity', True),
    'TAqh AntAjyh': ('production capacity', False),
    'TAqh t$gylyh': ('operating capacity', False),
    'mwAqf syArAt': ('parking spaces', False),
    'mHTh wqwd': ('fuel station', True),
    'mHTAt wqwd': ('fuel stations', False),
    'nqTh tjmE': ('assembly point', True),
    'wsylh nql': ('means of transport', False),
    'wsA}l nql': ('means of transport', False),
    'nql EAm': ('public transport', False),
    'dwrAt myAh': ('toilets', False),
    'dwrh myAh': ('toilet', True),
    'swr xArjy': ('outer wall', True),
    'rqm tslsly': ('serial number', True),
    'rqm mslsl': ('serial number', True),
    'rqm mwHd': ('unified number', True),
    'rqm mErf': ('identifier', True),
    'rqm HAsb': ('computer number', True),
    'm&ssh tElymyh': ('educational institution', True),
    "AEDA' hy}h tdrys": ('teaching staff', False),
    'hy}h tdrys': ('teaching staff', False),
    '*wy AEAqh': ('people with disabilities', False),
    'bld mn$A': ('country of origin', True),
    'n$AT AqtSAdy': ('economic activity', True),
    'msAHh klyh': ('total area', False),
    'msAHh AjmAlyh': ('total area', False),
    'Twl kly': ('total length', False),
    'ArtfAE mbny': ('building height', False),
    'ArADy zrAEyh': ('agricultural land', False),
    "snh An$A'": ('year of construction', True),
    "snh bnA'": ('year of construction', True),
    "EAm An$A'": ('year of construction', True),
    'sEr Srf': ('exchange rate', True),
    'snh tAsys': ('year of establishment', True),
    'tAryx mylAd': ('date of birth', True),
    'tAryx wfAh': ('date of death', True),
    'mkAn mylAd': ('place of birth', True),
    'rqm lwHh': ('plate number', True),
    'rqm jwAz': ('passport number', True),
    'rqm HsAb': ('account number', True),
    'qymh mDAfh': ('value added', False),
    'Drybh qymh mDAfh': ('value added tax', False),
    'xlyh $msyh': ('solar cell', True),
    'nfAyAt Slbh': ('solid waste', False),
    'mHTh mEAljh': ('treatment plant', True),
    'mHTh tHlyh': ('desalination plant', True),
    "mHTh khrbA'": ('power station', True),
    'grfh tfty$': ('inspection chamber', True),
    'HAlh An$A}yh': ('structural condition', False),
    'f}h Emryh': ('age group', True),
    'f}At Emryh': ('age groups', False),
    'A$Arh mrwr': ('traffic signal', True),
    'A$Arh mrwryh': ('traffic signal', True),
    'A$Arh Dw}yh': ('traffic signal', True),
    'qwh Eml': ('labor force', True),
    'Hd AqSy': ('upper limit', True),
    'Hd AEly': ('upper limit', True),
    'Hd Adny': ('lower limit', True),
    'Hd srEh': ('speed limit', True),
    'Tryq EAm': ('public road', True),
    'mbny EAm': ('public building', True),
    'mst$fy EAm': ('public hospital', True),
    'qTAE EAm': ('public sector', True),
    'nsbh m}wyh': ('percentage', True),
    'drjh m}wyh': ('degrees Celsius', False),
    'drjh HrArh m}wyh': ('temperature', False),
    'mjmwE kly': ('overall total', True),
    'AjmAly kly': ('overall total', True),
    'mlf mrfq': ('attached file', True),
    "Hd bnA'": ('building line', True),
    'dwlh qTr': ('State of Qatar', False),
    'skAn qTr': ('population of Qatar', False),
    'AsthlAk TAqh': ('energy consumption', False),
    'mHl Eml': ('workplace', True),
    'mHl mylAd': ('place of birth', True),
    'mHl AqAmh': ('place of residence', True),
    '$bkh Srf': ('drainage network', True),
    'Srf zrAEy': ('agricultural drainage', False),
    '$bkh Srf SHy': ('sewerage network', True),
    'rqm qwmy': ('national identity number', True),
    'bTAqh tmwyn': ('ration card', True),
    'm&hl drAsy': ('academic qualification', True),
    'HAlh Emlyh': ('employment status', False),
    'HAlh tElymyh': ('education status', False),
    'HAlh tAhylyh': ('rehabilitation status', False),
    'mwqf tnfy*': ('implementation status', False),
    'mwqf tnfy*y': ('implementation status', False),
    'mwqf m$rwE': ('status of the project', False),
    'mAdh tSnyE': ('material', True),
    'mAdh SnE': ('material', True),
    'mAdh sqf': ('material of the roof', False),
    'mAdh jdrAn': ('material of the walls', False),
    "mAdh An$A'": ('construction material', True),
    "mwAd bnA'": ('building materials', False),
    'mwAd xTrh': ('hazardous materials', False),
    'mwAd kymyA}yh': ('chemicals', False),
    'myAh EAdmh': ('wastewater', False),
    'hlAl AHmr': ('Red Crescent', False),
    'mrkz hlAl AHmr': ('Red Crescent center', True),
    'mrkz dfAE mdny': ('civil defense center', True),
    'mrkz SHy': ('health center', True),
    'mrkz $bAb': ('youth center', True),
    'Amr Eml': ('work order', True),
    "tAryx AnthA'": ('end date', True),
    "tAryx bd'": ('start date', True),
    'tAryx bdAyh': ('start date', True),
    'tAryx nhAyh': ('end date', True),
    'dxl $hry': ('monthly income', False),
    'dxl snwy': ('annual income', False),
    'qAE': ('bottom', True),
    'mnswb qAE': ('bottom level', True),
    'mnswb ArD': ('ground level', True),
    'mnswb myAh': ('water level', True),
    'mnswb sTH': ('surface level', True),
    'mnswb myAh jwfyh': ('groundwater level', True),
    'AHdAvy $rqy': ('easting', True),
    'AHdAvy $mAly': ('northing', True),
    'AHdAvy syny': ('X coordinate', True),
    'AHdAvy SAdy': ('Y coordinate', True),
    'AHdAvyAt $rqyh': ('easting', True),
    'AHdAvyAt $mAlyh': ('northing', True),
    'qwh AstyEAbyh': ('capacity', True),
    'qdrh AstyEAbyh': ('capacity', True),
    'qdrh mvbth': ('installed capacity', False),
    'slTh m$rfh': ('supervising authority', True),
    'jhh mAlkh': ('owning agency', True),
    'jhh m$rfh': ('supervising agency', True),
    'jhh mnf*h': ('implementing agency', True),
    'jhh mSdrh': ('issuing agency', True),
    'tElym AsAsy': ('basic education', False),
    'tElym EAly': ('higher education', False),
    'mrHlh tElymyh': ('school stage', True),
    'mrAHl tElymyh': ('school stages', False),
    'Sf drAsy': ('school grade', True),
    'fSl drAsy': ('classroom', True),
    'fSwl drAsyh': ('classrooms', False),
    'grfh Sfyh': ('classroom', True),
    'grf Sfyh': ('classrooms', False),
    'snh drAsyh': ('school year', True),
    'EAm drAsy': ('school year', True),
    'ryAD ATfAl': ('kindergartens', False),
    'rwDh ATfAl': ('kindergarten', True),
    'kwd': ('code', True),
    'mslsl': ('serial number', True),
    'xT syr': ('route', True),
    'xT myAh': ('water line', True),
    '$bkh myAh': ('water network', True),
    "$bkh khrbA'": ('electricity network', True),
    '$bkh Trq': ('road network', True),
    'tyAr khrbA}y': ('electric current', False),
    'wDE HAly': ('current state', True),
    'wAqE HAly': ('current state', True),
    'HAlh rAhnh': ('current state', True),
    'dwr ArDy': ('ground floor', True),
    'TAbq ArDy': ('ground floor', True),
    'lwn b$rh': ('skin color', False),
    'fSylh dm': ('blood group', True),
    'mnswb ArD TbyEyh': ('natural ground level', True),
    'ArqAm hwAtf': ('telephone numbers', False),
    'nTAq jgrAfy': ('geographic area', True),
    'mrAfq EAmh': ('public facilities', False),
    'xdmAt EAmh': ('public services', False),
    "msAHh xDrA'": ('green area', True),
    'msAHh mbnyh': ('built-up area', True),
    'msAHh msTHh': ('floor area', True),
    "nsbh bnA'": ('building coverage ratio', True),
    "mEAml bnA'": ('floor area ratio', True),
    'mEAml AstglAl': ('floor area ratio', True),
    'kvAfh bnA}yh': ('building density', False),
    'ArtfAE AqSy': ('maximum height', True),
    'ErD $ArE': ('street width', False),
    'snd mlkyh': ('title deed', True),
    'Sk mlkyh': ('title deed', True),
    'wvyqh mlkyh': ('title deed', True),
    'sjl EqAry': ('land register', True),
    'sjl Eyny': ('land register', True),
    'DbT jwdh': ('quality control', False),
    '$rkh mstAjrh': ('tenant company', True),
    'jhh mstAjrh': ('tenant agency', True),
    'nwE mAdh tSnyE': ('type of material', False),
    'AdArh EAmh': ('general department', True),
    'Hdwd mjAwrh': ('adjacent boundaries', False),
    'Hdwd mjAwrh $mAlA': ('adjacent boundary to the north', True),
    'Hdwd mjAwrh jnwbA': ('adjacent boundary to the south', True),
    'Hdwd mjAwrh $rqA': ('adjacent boundary to the east', True),
    'Hdwd mjAwrh grbA': ('adjacent boundary to the west', True),
    'AbEAd mwqE $mAlA': ('dimension of the site on the north side', True),
    'AbEAd mwqE jnwbA': ('dimension of the site on the south side', True),
    'AbEAd mwqE $rqA': ('dimension of the site on the east side', True),
    'AbEAd mwqE grbA': ('dimension of the site on the west side', True),
    'drAsAt txTyTyh': ('planning studies', False),
    'AtSAl myAh $rb': ('connection to drinking water', True),
    'xTwT syr': ('routes', False),
    'EnSr xlsh': ('illegal connection', True),
    'wSlAt xlsh': ('illegal connections', False),
    'mHw Amyh': ('literacy', False),
    'fdAn': ('area in feddans', False),
    'qyrAT': ('area in qirats', False),
    'msTH': ('floor area', True),
    'rSyf m$Ah': ('sidewalk', True),
    'm$Ah': ('pedestrians', False),
    '$hr kAnwn Awl': ('December', False),
    'kAnwn Awl': ('December', False),
    'kAnwn vAny': ('January', False),
    't$ryn Awl': ('October', False),
    't$ryn vAny': ('November', False),
    'HzyrAn': ('June', False),
    'Aylwl': ('September', False),
    'TlAb Sf': ('students of the grade', False),
    'hwAtf': ('telephones', False),
    'lwHh Ar$Adyh': ('guide sign', True),
    'lwHh AElAnyh': ('advertising panel', True),
    'Twl qAEdh': ('length of the base', True),
    'mdArs bnyn': ("boys' schools", False),
    'mdArs bnAt': ("girls' schools", False),
    'mSdr mA}y': ('water source', True),
    'nTAq zmny': ('time window', True),
    'Slh qrAbh': ('kinship', False),
    'Slh rb Asrh': ('relationship to the head of the household', False),
    'rqm bTAqh': ('card number', True),
    'bTAqh Drybyh': ('tax card', True),
    'mnTqh SnAEyh': ('industrial area', True),
    'mnTqh sknyh': ('residential area', True),
    'nqTh rSd': ('monitoring point', True),
    'mHTh rSd': ('monitoring station', True),
    'mHTh mtrw': ('metro station', True),
    'mHTh rfE': ('lift station', True),
    'mHTh Dx': ('pumping station', True),
    'mHTh tnqyh': ('treatment plant', True),
    'grf tfty$': ('manholes', False),
    'zAwyh smt': ('azimuth', True),
    'AtjAh syr': ('direction of travel', True),
    'Hrkh mrwr': ('traffic', False),
    'Hjm mrwr': ('traffic volume', True),
    'HAdv mrwry': ('traffic accident', True),
    'HwAdv mrwryh': ('traffic accidents', False),
    "xT khrbA'": ('power line', True),
    'Emwd AnArh': ('lighting pole', True),
    'AEmdh AnArh': ('lighting poles', False),
    'HAwyh nfAyAt': ('waste container', True),
    'HAwyAt nfAyAt': ('waste containers', False),
    'rqm ArD': ('parcel number', True),
    'rqm qTEh ArD': ('parcel number', True),
    'rqm mxTT': ('plan number', True),
    'rqm blwk': ('block number', True),
    'rqm HwD': ('basin number', True),
    'Asm mstxdm': ('user name', True),
    'byAn AETAl': ('description of the faults', True),
    'byAn AEmAl': ('description of the works', True),
    'AEly mnswb': ('highest level', True),
    'mnswb AEly': ('top level', True),
    'dxl frd': ('income per person', False),
    'AmtlAk ArD': ('land ownership', False),
    'Asm m&jr': ('name of the lessor', True),
    'mrHlh vAnyh': ('second phase', True),
    'mqyAs rsm': ('map scale', True),
    'mwrd mA}y': ('water resource', True),
    'mwqf HAflAt': ('bus stop', True),
    'jAr tnfy*': ('under implementation', False),
    "jAr An$A'": ('under construction', False),
    'mwqf HAly': ('current status', False),
    'mwqf qAnwny': ('legal status', False),
    'mwqf ArD': ('status of the land', False),
    'HsAb jAry': ('current account', True),
    'xlAyA nHl': ('beehives', False),
    'xlAyA Hdyvh': ('modern beehives', False),
    'xlAyA tqlydyh': ('traditional beehives', False),
    'AskAn AjtmAEy': ('social housing', False),
    'lwH $msy': ('solar panel', True),
    'lwHh tHkm': ('control panel', True),
    'mAnE SwAEq': ('lightning arrester', True),
    'mkbr Swt': ('loudspeaker', True),
    'rEAyh SHyh': ('health care', False),
    'rEAyh SHyh Awlyh': ('primary health care', False),
    'rEAyh Awlyh': ('primary care', False),
    'vrwh HywAnyh': ('livestock', False),
    'vrwh smkyh': ('fish stock', False),
    "gTA' nbAty": ('plant cover', False),
    'sTH ArD': ('land surface', False),
    'mstwy bHr': ('sea level', False),
    '*wy AHtyAjAt xASh': ('people with special needs', False),
    'AHtyAjAt xASh': ('special needs', False),
    'kbAr sn': ('older people', False),
    'Sndwq mEwnh': ('aid fund', True),
    'Sndwq mEwnh wTnyh': ('national aid fund', True),
    'hAtf mHmwl': ('mobile phone', True),
    'DgT EAly': ('high voltage', False),
    'DgT mtwsT': ('medium voltage', False),
    'DgT mnxfD': ('low voltage', False),
    'jhd EAly': ('high voltage', False),
    'jhd mtwsT': ('medium voltage', False),
    'jhd mnxfD': ('low voltage', False),
    'yAf Dw}yh': ('fiber optics', False),
    'yAf bSryh': ('fiber optics', False),
    'myAh sTHyh': ('surface water', False),
    'sywl AmTAr': ('flash floods', False),
    'tEdAd skAny': ('population census', False),
    'Edd mrAt twqf': ('number of stops', False),
    'Edd HAlAt': ('number of cases', False),
    'Edd mrAt': ('number of times', False),
    'sbl Ey$': ('livelihoods', False),
    'swq Eml': ('labor market', True),
    'frS Eml': ('job opportunities', False),
    'yd EAmlh': ('labor', False),
    'rqm mrjEy': ('reference number', True),
    'TAbE zmny': ('timestamp', True),
    'sAEAt Eml': ('working hours', False),
    "wqt bd'": ('start time', True),
    "wqt AnthA'": ('end time', True),
    'wqt wSwl': ('arrival time', True),
    'wqt mgAdrh': ('departure time', True),
    'tAryx wSwl': ('arrival date', True),
    'HAsb Aly': ('computer', True),
    'nZAm mElwmAt': ('information system', True),
    'nZm mElwmAt jgrAfyh': ('geographic information systems', False),
    'wzArh mAlyh': ('Ministry of Finance', False),
    'SHf EqAryh': ('land register pages', False),
    'mHTh tHwyl': ('transformer station', True),
    'A$ArAt Dw}yh': ('traffic lights', False),
    'A$ArAt mrwryh': ('traffic signs', False),
    'lwHAt Ar$Adyh': ('guide signs', False),
    'lwHAt AElAnyh': ('advertising panels', False),
    "HAlh bnA'": ('condition of the building', True),
    'HAlh mbny': ('condition of the building', True),
    'HAlh Tryq': ('condition of the road', True),
    'HAlh rSyf': ('condition of the sidewalk', True),
    'HAlh ASl': ('condition of the asset', True),
    'rqm ASl': ('asset number', True),
    'Asm ASl': ('name of the asset', True),
    'nwE ASl': ('type of the asset', True),
    'wSf ASl': ('description of the asset', True),
    'nwE n$AT': ('type of activity', True),
    "sw' tg*yh": ('malnutrition', False),
    'mdxl byAnAt': ('data entry clerk', True),
    'mdxlh byAnAt': ('data entry clerk', True),
    'TfAyh Hryq': ('fire extinguisher', True),
    'mTfAh Hryq': ('fire extinguisher', True),
    'TfAyAt Hryq': ('fire extinguishers', False),
    'ATfA}yAt Hryq': ('fire extinguishers', False),
    'An*Ar Hryq': ('fire alarm', True),
    '$A$h ErD': ('display screen', True),
    '$A$At ErD': ('display screens', False),
    'zrAEh mHASyl': ('crop growing', False),
    'zrAEh A$jAr': ('tree planting', False),
    'mblg mtbqy': ('remaining amount', True),
    'mlHq AdAry': ('administrative annex', True),
    'qAEAt drAsyh': ('classrooms', False),
    'qAEh drAsyh': ('classroom', True),
    'nAf*h wqt': ('time window', True),
    'mrkz hndsy': ('geometric center', True),
    'mnTqh ryADyh': ('sports area', True),
    'AHdAvy dA}rh ErD': ('latitude', False),
    'AHdAvy xT Twl': ('longitude', False),
    'rmz dwlh': ('country code', True),
    'nsbh AnjAz': ('completion percentage', True),
    'nsbh AktmAl': ('completion percentage', True),
    'nsbh tnfy*': ('completion percentage', True),
    "mEAml ktlh bnA'": ('floor area ratio', True),
    "ktlh bnA'": ('building mass', False),
    "xT bnA'": ('building line', True),
    "rxS bnA'": ('building permits', False),
    "mAdh bnA'": ('building material', True),
    "tAryx bnA'": ('date of construction', True),
    'Emr mbny': ('age of the building', True),
    'Edd AdwAr': ('number of floors', False),
    'Edd TwAbq': ('number of floors', False),
    'ArtfAE msmwH': ('permitted height', True),
    'AstEmAl ArADy': ('land use', False),
    'rqm blk': ('block number', True),
    'rqm EqAr': ('property number', True),
    'rqm Sk': ('deed number', True),
    'tAryx Sk': ('date of the deed', True),
    'rqm ADAfy': ('additional number', True),
    'EnwAn wTny': ('national address', True),
    'nqTh rbT': ('connection point', True),
    "mHTh tHwyl khrbA'": ('electrical substation', True),
    'mHTh frEyh': ('substation', True),
    'xT AnAbyb': ('pipeline', True),
    'Hryq Hryq': ('fire', True),
    'mAx* myAh': ('water intake', True),
    'Hnfyh Hryq': ('fire hydrant', True),
    'HnfyAt Hryq': ('fire hydrants', False),
    'fwhh Hryq': ('fire hydrant', True),
    'mstwy sTH bHr': ('sea level', False),
    'mstwy sTH ArD': ('ground level', False),
    'mnswb sTH ArD': ('ground level', True),
    'mnswb sTH bHr': ('sea level', True),
    "mnswb mA'": ('water level', True),
    'mnswb tSmymy': ('design level', True),
    'Hrm Tryq': ('right-of-way of the road', True),
    'mwAd Slbh': ('solids', False),
    'mwAd Slbh *A}bh': ('dissolved solids', False),
    'Aksjyn *A}b': ('dissolved oxygen', False),
    'srEh ryAH': ('wind speed', False),
    'AtjAh ryAH': ('wind direction', False),
    'rTwbh nsbyh': ('relative humidity', False),
    'srEh qSwy': ('maximum speed', False),
    'Hrkh mrwryh': ('traffic', False),
    'mEdl nmw': ('growth rate', True),
    'mEdl wfyAt': ('death rate', True),
    'mEdl mwAlyd': ('birth rate', True),
    'Edd wfyAt': ('number of deaths', False),
    'Hjm Asrh': ('household size', False),
    'kvAfh skAn': ('population density', False),
    'mdynh SnAEyh': ('industrial city', True),
    'mnATq SnAEyh': ('industrial areas', False),
    'mnTqh Hrh': ('free zone', True),
    'qTAE xAS': ('private sector', True),
    'qTAE Hkwmy': ('government sector', True),
    'xzAn myAh': ('water tank', True),
    'xzAnAt myAh': ('water tanks', False),
    'EdAd myAh': ('water meter', True),
    "EdAd khrbA'": ('electricity meter', True),
    'b}r myAh': ('water well', True),
    'AbAr myAh': ('water wells', False),
    'wHdh AdAryh': ('administrative unit', True),
    'mjmE skny': ('residential complex', True),
    'jhh ms&wlh': ('responsible agency', True),
    'jhh ms}wlh': ('responsible agency', True),
    'HAlh SHyh': ('health condition', False),
    'HAlh fnyh': ('technical condition', False),
    'HAlh t$gylyh': ('operating condition', False),
    'HAlh Eml': ('employment status', False),
    'qTE Tryq': ('road closure', False),
    'qTE A$jAr': ('tree felling', False),
    "qTE khrbA'": ('power cut', False),
    'qTE myAh': ('water cut', False),
    "AnqTAE khrbA'": ('power outage', False),
    'AnqTAE myAh': ('water outage', False),
    'AEAdh drAsh': ('restudy', False),
    'AEAdh tAhyl': ('rehabilitation', False),
    'AEAdh tdwyr': ('recycling', False),
    "AEAdh bnA'": ('reconstruction', False),
    "AEAdh An$A'": ('reconstruction', False),
    'AEAdh AEmAr': ('reconstruction', False),
    'AEAdh twTyn': ('resettlement', False),
    'AEAdh AstxdAm': ('reuse', False),
    'AEAdh hyklh': ('restructuring', False),
    'AEAdh tnZym': ('reorganization', False),
    'AEAdh sflth': ('repaving', False),
    'AEAdh rSf': ('repaving', False),
    'myAh mTr': ('rainwater', False),
    'jzyrh wsTyh': ('median strip', True),
    'xT m$Ah': ('pedestrian crossing', True),
    'mmr m$Ah': ('pedestrian crossing', True),
    'Ebwr m$Ah': ('pedestrian crossing', True),
    'rqm tg*yh': ('feeder number', True),
    'A$jAr zytwn': ('olive trees', False),
    '$jrh zytwn': ('olive tree', True),
}
_LISTS = (NOUNS, PLURALS, UNCOUNTED, MEASURES, ADJECTIVES)
_JOINING = {"w": "and", "Aw": "or", "fy": "in", "mn": "from", "AlY": "to", "Aly": "to", "Ely": "on", "En": "about",
            "Hsb": "by", "lkl": "per", "mE": "with", "bdwn": "without", "dAxl": "inside", "xArj": "outside",
            "xlAl": "during", "byn": "between", "qbl": "before", "bEd": "after", "tHt": "under", "fwq": "above"}
_IN_LANGUAGE = {word: language for language, words in {
    "Arabic": "Erby Erbyh bAlErby bAlErbyh AlErby AlErbyh ErbY", "English": "Anjlyzy Anjlyzyh bAlAnjlyzy bAlAnjlyzyh AlAnjlyzy AlAnjlyzyh Anklyzy Anklyzyh bAlAnklyzy bAlAnklyzyh AlAnklyzy AlAnklyzyh"}.items()
    for word in words.split()}
# Common words that are cut after three letters and the article.
_CUT = {"mnT": "mnTqh", "kvA": "kvAfh", "mSd": "mSdr", "Enw": "EnwAn", "tSn": "tSnyf", "tAr": "tAryx"}
# A form tells the reader to enter, choose or state something.
_REQUESTS = frozenset("Adxl Axtr Hdd".split())
_CALENDARS = {"hjry": "Hijri", "mylAdy": "Gregorian"}
_VEHICLES = frozenset("syArh HAflh qTAr".split())
# These stand before a noun and describe it.
_SUPERLATIVES = {"Axr": "last", "Aqrb": "nearest", "AEly": "highest", "Aqdm": "oldest", "Akbr": "largest", "ATwl": "longest"}
_LONGEST = 400
_GENERIC = frozenset("count number name type value code area percentage field description".split())
# Feminine words without the usual ending, or words that take both.
_UNMARKED = frozenset("ArD b}r Tryq rwH $ms nAr dAr Eyn khrbA SHrA swq HAl nfs yd sn krsy myAh myA mAl mr>p".split())
_OF_BUILDINGS = frozenset("age code condition height identifier name number owner photo status type use".split())
# The second meaning of a word, and the words in an English name that show it. An empty meaning lets the name decide.
_SENSES = {word: (second, frozenset(english.split())) for word, second, english in (re.split(" ?[=:] ?", line) for line in """
bnA' = building : building buildings bldg structure
An$A' = : created creation create creating installation installed install
AnthA' = end : end ends finish completion
wSwl = arrival : arrival arrive arrives
mnTqh = zone : zone zoning
mrkz = district : district markaz dist
dfEh = batch : batch
rsm = drawing : drawing digitization digitizing
$rwT = : condition
mjAwrh = neighborhood : neighborhood neighbourhood
mqATEh = * : sector district
wlAyh = * : wilayat willayat wilaya
tjmE = gathering : gathering assembly crowd
tjmEAt = gatherings : gatherings gathering assembly crowd
lwHh = plate : plate plates
mblg = reporter : reporter informant
jywlwjy = geologist : geologist
HsAs = sensitive : sensitive
HwD = block : block blocks
mjAl = : activity domain scope range
ASdAr = * : version release edition
rSyf = : curb platform berth pier
AElAn = announcement : announcement
mEAlm = features : feature features
$HnAt = charges : charging charge charges
$Hn = charging : charging charge
mrAqb = inspector : inspector
mr$H = filter : filter
mjry = channel : channel channels
AstbdAl = substitution : substitution
mEAlj = processor : processor handler
Asrh = beds : bed beds
ErD = view : view views display
ktlh = block : block blocks
mSrwf = consumption : consumption consumed usage
mlAHZAt = notes : note notes comment comments
mlAHZh = note : note notes comment comments
Tlb = order : order orders
jns = gender : gender
Twl = height : height
ArtfAE = elevation : elevation altitude
TAqh = capacity : capacity
rxSh = license : license licence lic
rxS = licenses : license licenses
mEAml = factories : factory factories
mdyryh = district : district
AsnAd = assignment : assignment
qTAE = section : section
Hml = pregnancy : pregnancy pregnant pregnancies maternal maternity
Srf = exchange : exchange currency bank
mElm = teacher : teacher teachers instructor
shm = arrow : arrow arrows
Eyn = : eye eyes
nwE = gender : gender sex
jhh = * : side direction
mqyAs = scale : scale
dqh = resolution : resolution
qTr = country : country
msAr = lane : lane lanes
msArAt = lanes : lane lanes
HAlh = case : case cases
HAlAt = cases : case cases
""".strip().splitlines())}
# Other words with more than one meaning. A clear English name that shares nothing with the translation decides.
_DOUBTFUL = frozenset("ErD mrfq msAr mwqf mwAqf Asrh jAr mwrd mwArd fSl jns dwr mqrr msH msAHh Eyn Eywn".split())
# These words have two readings, and neither is much more likely. Without one of these words in the name the meaning stays open.
_UNSETTLED = {word: frozenset(english.split()) for word, english in (line.split(" = ") for line in """
mrkz = center centre centers centres cntr ctr
rsm = fee fees charge toll amount amt
dfEh = payment pay paid installment pmt amount amt
wlAyh = state states province governorate region wilayat wilayah
tjmE = community communities
tjmEAt = community communities
lwHh = panel panels
mblg = amount amt amnt cost fee fees price value payment paid sum total budget
jywlwjy = geological geology geologic geo rock lithology
jywlwjyh = geological geology geologic geo rock lithology
mjAwrh = adjacent adjoining neighboring adj
mqATEh = province provinces region county
klyh = college faculty
tAryx wDE = status state situation condition
HsAs = sensor sensors snsr
mmyz = unique distinctive
bdyl = alternative alternate alt
bdylh = alternative alternate alt
tSryf = drainage drain
mdxl = entrance entrances
HAlh bnA' = building bldg bld
""".strip().splitlines())}
_BODIES = frozenset("agency company contractor department institution organization authority".split())
# These describe the word after them: status of maintenance, but water network.
_ATTRIBUTES = frozenset("""years months days name number count type code date time status area length width height depth diameter size weight
    capacity quantity value price cost amount fee percentage rate average total density speed strength grade level phase
    duration period start end description address location place link photo reason goal result remark classification
    category order sequence source reference origin method means direction distance year month day hour importance
    priority severity lack bottom responsible_person names numbers types codes dates times costs fees percentages rates levels phases
    remarks methods sources reasons results""".split())
_MEASURED = frozenset("area length width height depth diameter distance".split())
_SYMBOLS = {"m": ("meters",), "km": ("kilometers",), **dict.fromkeys(("m2", "m\u00b2"), ("square meters", "meters")),
            **dict.fromkeys(("km2", "km\u00b2"), ("square kilometers", "kilometers"))}
_UNITS = {"m": "", "km": "", "m2": "", "km2": "", "m\u00b2": "", "km\u00b2": "", "mtr": "meters", "kylwmtr": "kilometers", "AmtAr": "meters", "dqyqh": "minutes", "dqA}q": "minutes", "sAEh": "hours", "Tn": "tons",
          "kylwjrAm": "kilograms",
          "mlm": "millimeters", "mlymtr": "millimeters", "sm": "centimeters", "sntymtr": "centimeters", "klm": "kilometers", "vAnyh": "seconds", "vwAny": "seconds",
          "ltr": "liters", "lytr": "liters", "ywm": "days", "AyAm": "days", "wAT": "watts", "fwlt": "volts", "Ambyr": "amperes",
          "qyrAT": "qirats", "qrAT": "qirats", "shm": "sahms", "$ykl": "shekels", "$yql": "shekels", "dynAr": "dinars", "dwlAr": "dollars", "drhm": "dirhams",
          "ryAlEmAny": "Omani rials", "ryAlsEwdy": "Saudi riyals", "hktAr": "hectares", "fdAn": "feddans", "dwnm": "dunams", "ryAl": "riyals"}


_LATIN = re.compile(r"[a-zA-Z]+[23\u00b2\u00b3]?")
# With these words a unit of size divides the amount: a price per square meter, but an area in square meters.
_AMOUNTS = frozenset("price prices cost costs rent density count number population".split())
_SIZES = ("meters", "kilometers", "hectares", "feddans", "dunams")


def _latin(found):
    """Keep a Latin unit or axis. Any other Latin word must not be read as Arabic in Latin letters."""
    word = found[0]
    return word if word.casefold() in _SYMBOLS or word in ("X", "Y") else word.upper() if word in ("x", "y") else " Q "


def cut_start(text):
    """Explain the whole first word of a name whose rest a shapefile cut off, such as the name of something."""
    tokens = [token for token in _TOKEN.findall((text or "").translate(_TO_SIGNS)) if not token.isdigit()]
    if re.search("[A-Za-z]", text or "") or len(tokens) != 2 or len(tokens[1]) > 3 or tokens[0].startswith("Al") or _word(tokens[1]) or not _word(tokens[0]):
        return ""
    english = _word(tokens[0])[0]
    return f"{english[0].upper()}{english[1:]} (the file format cut off the rest of the field name)" if english in _ATTRIBUTES else ""


_NUMBERED = re.compile(r"\A\s*(?:\d{1,3}(?:\.\d+)*|[\u0623-\u064a])\s*[.)-]+\s*(?=[\u0621-\u064a])")
_OTHER = re.compile(r"\s*(?:\u0623\u062e\u0631\u0649|\u0627\u062e\u0631[\u0649\u064a]?|\u0622\u062e\u0631|other)\s*[-:\u2013]\s*(?=.*[\u0621-\u064a]{2})", re.I)
_ASKED = re.compile(r"\A\s*(?:\u0645\u0627 ?(?:\u0647\u0648|\u0647\u064a) |\u0645\u0627 ?(?=\u0646\u0648\u0639 )|\u0643\u0645 (?=\u0639\u062f\u062f ))")
# The district it belongs to is the district.
_BELONGING = re.compile(r"\s+(?:\u0627\u0644)?\u062a\u0627\u0628\u0639(?:\u0629|\u0647)?\s+\u0644(?:\u0647\u0627|\u0647|\u0647\u0645)?\s*$")
# From 5-9, 5 to 9, or 5-9 years.
_BETWEEN = re.compile(r"(?:\s+\u0645\u0646)?\s+\(?(\d{1,3})\s*(?:[-\u2013]|[\u0625\u0627]\u0644\u0649)\s*(\d{1,3})\s*(\u0633\u0646\u0629|\u0633\u0646\u0647|\u0633\u0646\u0648\u0627\u062a|\u0639\u0627\u0645)?\)?\s*$")
_IF_ANY = re.compile(r"[\s(,\u060c]*[\u0625\u0627]\u0646 \u0648\u062c\u062f(?:\u062a)?[\s)]*$")
# A form tells the reader to state the other answer.
_STATE_OTHER = re.compile(r"\W*(?:(?:\u062d\u062f\u062f|\u063a\u064a\u0631|\u0623\u062e\u0631\u0649|\u0627\u062e\u0631\u0649)\W*){2}")


def one_form(text):
    """Remove the feminine ending that a form adds after a slash."""
    return re.sub(r"(?<=[\u0621-\u064a])/(?:\u0629|\u0647|\u0627\u062a|\u064a\u0646)(?![\u0621-\u064a])", "", text)


def _prepared(text):
    """Remove what a form adds to a label. Return the text and whether it asks for an answer that is not in the list."""
    text = re.sub(r"</?[a-zA-Z][^<>]*>", " ", text or "").replace("\u0631.\u0639", "\u0631\u064a\u0627\u0644\u0639\u0645\u0627\u0646\u064a").replace(
        "\u0631.\u0633", "\u0631\u064a\u0627\u0644\u0633\u0639\u0648\u062f\u064a")
    text = one_form(text)
    text = " ".join(_BELONGING.sub("", _IF_ANY.sub("", _NUMBERED.sub("", text, 1))).split())
    other = _OTHER.match(text)
    text = _ASKED.sub("", text[other.end():] if other else text, 1)
    # Built area 2017 (km2) is an area in 2017.
    return re.sub(r"\b((?:19|20)\d\d) (\([^()]+\))$", r"\2 \1", text), bool(other)


def is_arabic(text):
    """Say whether a label holds Arabic letters."""
    return bool(_ARABIC.search(text or ""))


@lru_cache(maxsize=8192)
def _word(token):
    """Return (English, kind, definite) for one word, or None. The kinds are noun, uncounted, adjective and measure."""
    for definite, word in ((False, token), (True, token[2:] if token.startswith("Al") else "")):
        if len(word) < 2:
            continue
        for kind, words in (("noun", NOUNS), ("plural", PLURALS), ("uncounted", UNCOUNTED), ("measure", MEASURES), ("adjective", ADJECTIVES)):
            if word in words:
                return words[word], kind, definite
    return None


def _bare(token):
    """Remove the article. The word for electronic only looks as if it had one."""
    if any(token in words for words in _LISTS):
        return token
    return token[2:] if token.startswith("Al") and (len(token) > 4 or _word(token)) else token


@lru_cache(maxsize=4096)
def _joined(token):
    """Divide words written without a space, such as the count of students, at the article of the second word."""
    for place in range(2, len(token) - 3):
        if token.startswith("Al", place) and _word(token[:place]):
            rest = (token[place:],) if _word(token[place:]) else _joined(token[place:])
            if rest:
                return token[:place], *rest
    return ()


@lru_cache(maxsize=4096)
def _completed(token):
    """Complete a word that a shapefile cut off, when only one meaning in the list begins with these letters."""
    stem = _bare(token)
    if stem in _CUT:
        return _CUT[stem]
    if len(stem) < 4:
        return ""
    found = {}
    for words in _LISTS:
        for word, meaning in words.items():
            if word.startswith(stem):
                # The plural and the singular have the same start, so take the singular.
                single = next((known for known in found if _plural(known) == meaning or _plural(meaning) == known), meaning)
                if len(word) < len(found.get(single, word + " ")):
                    found[single] = word
    return "Al" * (stem != token) + next(iter(found.values())) if len(found) == 1 else ""


def _ambiguous(token):
    """Say whether a word that fills the ten bytes of a shapefile name can be the start of a longer word."""
    known, stem = _word(token), _bare(token)
    if stem in ("Asm", "tAryx"):
        # Longer words with this start are rare in field names.
        return False
    return bool(known) and any(word != stem and word.startswith(stem) and meaning != known[0] and not meaning.startswith(known[0])
                               for words in _LISTS for word, meaning in words.items())


def _gender(token, kind):
    """Return f or m, or nothing where the ending does not show it. The plural of a thing takes a feminine adjective."""
    bare = _bare(token)
    if kind == "plural":
        return "" if bare.endswith("yn") else "f"
    if bare in _UNMARKED or bare.endswith(("yn", "At")):
        return ""
    return "f" if bare.endswith("h") else "m"


def _units(tokens, dated=False):
    """Group the words into [English, kind] from left to right. None means that the words do not fit together.

    Dated says that a year in digits follows.
    """
    units, genders, nouns, place, article = [], [], [], 0, False
    while place < len(tokens):
        if place + 1 < len(tokens) and tokens[place] in _SUPERLATIVES:
            rest = _units(tokens[place + 1:], dated)
            if tokens[place] == "Axr" and tokens[place + 1].startswith("Al"):
                # Before a word with the article it can also mean another.
                return None
            if not rest or rest[0][1] not in ("noun", "uncounted") or units and article:
                return None
            rest[0][0] = f"{_SUPERLATIVES[tokens[place]]} {rest[0][0]}"
            units += rest
            nouns += [english for english, _ in rest]
            break
        if place + 1 < len(tokens) and tokens[place] in ("gyr", "Algyr"):
            found = _word(tokens[place + 1])
            if not units or not found or found[1] != "adjective":
                return None
            units[-1][0] = f"non-{found[0]} {units[-1][0]}"
            place += 2
            continue
        for size in (4, 3, 2, 1):
            phrase = PHRASES.get(" ".join(map(_bare, tokens[place:place + size])))
            if phrase and place + size <= len(tokens):
                english, kind = phrase[0], "noun" if phrase[1] else "plural"
                break
        else:
            size, found = 1, _word(tokens[place])
            if not found:
                return None
            english, kind = found[:2]
        if english == "approved" and units and units[-1][0] in ("name", "number", "identity"):
            # The same word can mean the person who approved.
            return None
        if english == "center" and units and units[-1][0] == "section":
            # Side by side these are two kinds of police district.
            return None
        if english in ("males", "females") and units and units[-1][1] == "plural":
            units[-1][0] = f"{english[:-1]} {units[-1][0]}"
            place += size
            continue
        if len(units) == 1 and units[0][0] in ("males", "females") and kind == "plural" and place + size == len(tokens):
            units[0] = [english if english.endswith("women") else f"{units[0][0][:-1]} {english}", kind]
            place += size
            continue
        if english == "construction" and _bare(tokens[place]) == "bnA'" and units and units[-1][0] in _OF_BUILDINGS:
            # The same word is the act of building and the building.
            english, kind = "building", "noun"
        definite = tokens[place].startswith("Al") and _bare(tokens[place]) != tokens[place]
        if english == "year" and units and dated and place + 1 == len(tokens):
            # The digits that follow say it already.
            break
        if _bare(tokens[place]) == "EAm" and units:
            # After a noun this word for year means general or public.
            if not definite:
                return None
            english, kind = "general", "adjective"
        if english == "public" and units and units[-1][0] in ("comments", "condition", "description", "information", "manager", "notes", "remarks", "status"):
            english = "general"
        if kind in ("adjective", "measure"):
            if not units:
                # An adjective alone, such as residential in a table of counts, does not say what it describes.
                return None
            # A measure adjective belongs to the first noun: total area of the land. The others follow the last noun.
            # An adjective has the gender of its noun, so main can belong to the sources in main sources of income.
            order = range(len(units)) if kind == "measure" or english == "detailed" or units[0][0].startswith("coordinate") else range(len(units) - 1, -1, -1)
            agreeing = [index for index in order if genders[index] in ("", _gender(tokens[place], ""))]
            target = units[(agreeing or order)[0]]
            if english == "implementing" and target[0] not in _BODIES:
                english = "completed"
            if english == "existing" and target[0] in ("name", "number"):
                # Here the word is the person who does something.
                return None
            if english in target[0].split():
                return None
            target[0] = f"{english} {target[0]}"
        else:
            # Only the last noun of an Arabic genitive carries the article. Otherwise these are two separate things.
            if units and (article or english in ("average", "total")):
                return None
            if units and units[-1][0] in ("boundary", "boundaries") and english in _ATTRIBUTES:
                # The same word means a limit, as in the speed limit.
                return None
            units.append([english, kind])
            nouns.append(english)
            genders.append(_gender(tokens[place], "plural" if size == 1 and kind == "plural" else kind if size == 1 else ""))
            article = definite
        place += size
    if len(units) > 1 and units[0][0] == "energy":
        # Of a school or a hospital, the same word is the capacity.
        return None
    # The company of insurance reads better as the insurance company.
    for index in range(len(units) - 2, -1, -1):
        if units[index + 1][1] == "uncounted" and units[index][0].split()[-1] not in _ATTRIBUTES:
            # Annual contracts of maintenance are annual maintenance contracts.
            before = units[index][0].removesuffix(nouns[index])
            nouns[index:index + 2] = [f"{units[index + 1][0]} {nouns[index]}"]
            units[index:index + 2] = [[before + nouns[index], units[index][1]]]
    return units


def _plural(text):
    if re.search(r"(?:s|people|men|women|children|staff|population|waste|equipment|works|data|land)$", text):
        return text
    return text[:-1] + "ies" if re.search(r"[^aeiou]y$", text) else text + ("es" if re.search(r"(?:ch|sh|x)$", text) else "s")


def _chain(units):
    return " of ".join(("the " if kind == "noun" else "") + english for english, kind in units)


def _phrase(units):
    head, rest = units[0][0], units[1:]
    if not rest:
        return head
    follow = " of " * (len(rest) > 1) + _chain(rest[1:])
    first = _plural(rest[0][0]) if rest[0][1] == "noun" and rest[0][0] not in _ATTRIBUTES else rest[0][0]
    if head == "count":
        return f"number of {first}{follow}"
    if head == "total" and rest[0][0] == "count":
        return "total number of " + (_plural(rest[1][0]) if rest[1:] and rest[1][1] == "noun" else rest[1][0] if rest[1:] else "items") + "".join(
            f" of {'the ' * (kind == 'noun')}{english}" for english, kind in rest[2:])
    if head in ("total", "average"):
        return f"{head} {first if head == 'total' else rest[0][0]}{follow}"
    if head == "number" and len(rest) < 3:
        return f"{' '.join(english for english, _ in reversed(rest))} number"
    return f"{head} of {_chain(rest)}"


class Label:
    """Hold the parts of one Arabic label."""

    def __init__(self, text, cut=False):
        # A text of this length is no label, and the patterns below are slow on it.
        text = "" if len(text or "") > _LONGEST else text
        # ArcGIS writes three underscores for " / ". The inserted word is the Arabic or.
        # Price/m2 is a price for each square metre.
        text = re.sub("((?:\u0633\u0639\u0631|\u062a\u0643\u0644\u0641\u0629|\u0642\u064a\u0645\u0629)[^/]*)/ ?(?:\u06452|\u0645\u00b2|m2|m\u00b2)(?![\u0621-\u064a])", "\\1 \u0628\u0627\u0644\u0645\u062a\u0631 \u0627\u0644\u0645\u0631\u0628\u0639", text or "")
        text = re.sub(r"/|(?<=[^\W_])___(?=[^\W_])", " \u0627\u0648 ", text)
        text = re.sub(r"\+", " \u0648 ", text)
        between = _BETWEEN.search(text)
        self.between = ""
        if between and int(between[1]) < int(between[2]):
            text = text[:between.start()]
            self.between = f" {between[1]} to {between[2]}" + " years" * bool(between[3])
        states_other = bool(_STATE_OTHER.fullmatch(text))
        text, self.other = _prepared(text)
        text = _LATIN.sub(_latin, re.sub(r"['&}*$]", " ", text)).translate(_TO_SIGNS)
        self.tokens = [token if token not in "\u2013\u2014" else "-" for token in _TOKEN.findall(text)]
        # A line before a unit or an adjective, as in "area - square meters", divides nothing.
        self.tokens = [token for token, after in zip(self.tokens, [*self.tokens[1:], ""]) if token != "-" or not (
            not after or after.isdigit() or after in _SYMBOLS or after in _UNITS or after in _JOINING or _UNITS.get(after[1:].removeprefix("Al"))
            or (_word(after) or ("", ""))[1] in ("adjective", "measure"))]
        self.parts = None
        self.tail = ""
        self.states_other = states_other
        self.asks = False
        self._read(cut)

    def is_doubtful(self, words):
        """Say whether a word of the label has more than one meaning, and the words of the English name support none of them."""
        for token in self.tokens:
            bare = _bare(re.sub("^(?:ll|bAl|wAl)", "Al", token))
            if bare in _DOUBTFUL and not words & frozenset(_SENSES.get(bare, ("", ()))[1]) and not (
                    {word[:4] for word in (_word(bare) or ("",))[0].split() if word[:4] in self.meaning().casefold()} & {word[:4] for word in words}):
                return True
        return False

    def meaning_for(self, words):
        """Return the definition with the second meaning of a word where an English name shows it, or None where the name must decide."""
        text = self.meaning()
        # In a longer phrase, such as health center, the word is clear.
        bares = [_bare(re.sub("^(?:ll|bAl|wAl)", "Al", token)) for token in self.tokens]
        clear = {place for start in range(len(bares)) for size in (4, 3, 2) if " ".join(bares[start:start + size]) in PHRASES
                 and " ".join(bares[start:start + size]) not in _UNSETTLED for place in range(start, start + size)}
        for start in range(len(bares)):
            for phrase in (bares[start], " ".join(bares[start:start + 2])):
                if phrase == "mmyz" and next((bare for bare in bares[start - 1::-1] if (_word(bare) or ("", ""))[1] != "adjective"), "") in ("mErf", "rqm", "rmz"):
                    # A number or a code is unique, but a road can be a special one.
                    continue
                if phrase == "mrkz" and bares[start + 1:]:
                    # The district stands alone or at the end, but cultural center goes on.
                    continue
                if phrase in _UNSETTLED and start not in clear and not words & (_UNSETTLED[phrase] | _SENSES.get(phrase, ("", frozenset()))[1]):
                    return None
        for place, bare in enumerate(bares):
            if place in clear:
                continue
            second, shown = _SENSES.get(bare, ("", ()))
            if words & frozenset(shown) and not words & {(_word(bare) or ("",))[0]}:
                if not second or not _word(bare):
                    return None
                text = re.sub(rf"\b{_word(bare)[0]}s?\b", min(words & shown) if second == "*" else second, text, flags=re.I)
        return text[:1].upper() + text[1:]

    def _read(self, cut):
        tokens = self.tokens
        if tokens and tokens[-1].isdigit():
            number, tokens = tokens[-1], tokens[:-1]
            year = re.fullmatch(r"(?:19|20)\d\d", number)
            hijri = re.fullmatch(r"14\d\d", number)
            self.tail = f", {number}" if year else f", {number} AH" if hijri else f" {int(number)}" if len(number) < 3 else None
        if not tokens or self.tail is None or len(tokens) > 9:
            return
        # Digits at the end show that the word before them is whole.
        cut = cut and len(tokens) == len(self.tokens)
        if cut and _word(tokens[-1]) and _ambiguous(tokens[-1]):
            return
        if cut and not _word(tokens[-1]):
            tokens = [*tokens[:-1], _completed(tokens[-1]) or tokens[-1]]
        while len(tokens) > 1 and tokens[-1] in _IN_LANGUAGE and not (tokens[0] == "Edd" and tokens[-1].startswith("Al")):
            self.tail = f" in {_IN_LANGUAGE[tokens[-1]]}" + self.tail
            tokens = tokens[:-2] if tokens[-2] in ("bAllgh", "Allgh") and len(tokens) > 2 else tokens[:-1]
        if len(tokens) > 1 and tokens[0] in _REQUESTS:
            tokens = tokens[1:]
        done = len(tokens) > 2 and tokens[0] == "hl" and tokens[1] in ("tm", "tmt")
        if done:
            tokens = tokens[2:]
        if len(tokens) > 2 and _bare(tokens[-1]) in _CALENDARS:
            self.tail = f" ({_CALENDARS[_bare(tokens[-1])]})" + self.tail
            tokens = tokens[:-1]
        asks = len(tokens) > 2 and tokens[0] == "hl" and tokens[1] in ("ywjd", "twjd", "ytwfr", "ttwfr")
        if asks:
            tokens = tokens[2:]
        parts, words = [], []
        # A phrase can hold words that mean nothing alone, or a joining word, such as above in above sea level.
        phrased = {inside for place in range(len(tokens)) for size in (4, 3, 2)
                   if place + size <= len(tokens) and " ".join(map(_bare, tokens[place:place + size])) in PHRASES
                   for inside in range(place, place + size)}
        for place, token in enumerate(tokens):
            if place in phrased:
                words.append(token)
                continue
            if words and words[0] in (("unit", "meters"), ("unit", "kilometers")) and _bare(token) in ("mrbE", "mkEb"):
                words = [("unit", f"{'square' if _bare(token) == 'mrbE' else 'cubic'} {words[0][1]}")]
                continue
            if words and isinstance(words[0], tuple) and (token in _SYMBOLS or token in _UNITS):
                # The symbol repeats the unit before it, as in area in meters (m2). Any other pair is a ratio or a mistake.
                if words[0][1] not in _SYMBOLS.get(token, ()):
                    return
                words = [("unit", _SYMBOLS[token][0])]
                continue
            if token in _UNITS and words and not (_word(token) and (place + 1 < len(tokens) or words[-1] in ("Edd", "sEr", "tklfh", "klfh", "rsm", "rswm", "Ajrh", "Ajr", "Asm", "mrHlh", "qymh", "qrA'h"))):
                if not _UNITS[token] and (token != _bare(tokens[-1]) or not _word(words[0]) or _word(words[0])[0] not in _MEASURED):
                    return
                if _UNITS[token]:
                    parts.append((words, "in"))
                    words = [("unit", _UNITS[token])]
                continue
            if token == "-":
                if not words:
                    return
                parts.append((words, "-"))
                words = []
            elif token == "Aw" and words and isinstance(words[0], tuple):
                # Liters per second is no liters or second.
                return
            elif token in _JOINING and words:
                # The direction about a place is the direction from it.
                parts.append((words, "from" if token == "En" and _bare(words[-1]) in ("AtjAh", "msAfh", "bEd") else _JOINING[token]))
                words = []
            elif token == "Aqrb" and not words:
                words.append(token)
            elif _word(token) and not (words and token == "wjhh"):
                # After another word this is "and agency", not a destination.
                words.append(token)
            elif words and token[0] == "w" and _word(token[1:]):
                parts.append((words, "and"))
                words = [token[1:]]
            elif words and token[0] in "bl" and _UNITS.get(token[1:].removeprefix("Al")):
                parts.append((words, "in"))
                words = [("unit", _UNITS[token[1:].removeprefix("Al")])]
            elif words and token[0] == "l" and token[1:] in _SUPERLATIVES and token != "lAxr":
                parts.append((words, "to"))
                words = [token[1:]]
            elif words[1:] and token.startswith("bAl") and _bare(words[-1]) in ("xAS", "xASh") and _word(token[1:]):
                # The number that belongs to the authority.
                parts.append((words[:-1], "of"))
                words = [token[1:]]
            elif words and token.startswith("ll") and _word("Al" + token[2:]):
                parts.append((words, "for"))
                words = ["Al" + token[2:]]
            elif words and token[0] == "l" and _word(token[1:]):
                parts.append((words, "for"))
                words = [token[1:]]
            elif words and token[0] == "b" and isinstance(words[-1], str) and _bare(words[-1]) in ("AtSAl", "twSyl", "rbT") and _word(token[1:]):
                parts.append(([*words[:-1], "twSylh"], "to"))
                words = [token[1:]]
            elif words and token.startswith("bAl") and _word(token[1:]):
                parts.append((words, "by" if token[3:] in _VEHICLES else "in"))
                words = [token[1:]]
            elif token in ("X", "Y") and words:
                parts.append((words, token.upper()))
                words = []
            elif _joined(token):
                words.extend(_joined(token))
            else:
                return
        parts.append((words, ""))
        if not all(words for words, _ in parts[:-1]) or (not parts[-1][0] and parts[-2:-1] and parts[-2][1] not in ("X", "Y")):
            return
        groups = []
        for words, joint in parts:
            if words and isinstance(words[0], tuple):
                if words[1:]:
                    return
                unit = words[0][1]
                english = {word for units, _ in groups for words, _ in units for word in words.split()}
                if english & {"value", "values"} and unit.endswith(_SIZES) and not english & (_MEASURED | {"elevation", "level"}):
                    # The value of land in square meters can be a price for each of them.
                    return
                if groups and groups[-1][1] == "in" and unit.endswith(_SIZES) and english & _AMOUNTS:
                    groups[-1] = groups[-1][0], "per"
                    unit = unit[:-1]
                groups.append(([[unit, "unit"]], joint))
                continue
            units = _units(words, self.tail.startswith(",")) if words else []
            if units is None:
                return
            groups.append((units, joint))
        if self.tail[1:].isdigit() and len(groups) == 1 and len(groups[0][0]) == 1 and groups[0][0][0][0] in _GENERIC:
            # Count 21 tells the reader nothing.
            return
        if done and (len(groups) > 1 or groups[0][0][0][1] != "uncounted"):
            return
        self.asks = "done" if done else asks
        self.parts = groups

    def meaning(self):
        """Return the English definition, or an empty string."""
        if self.states_other:
            return "Other answer, in words"
        if not self.parts:
            return ""
        text, before = "", ""
        for units, joint in self.parts:
            if units:
                article = before in ("in", "of", "from", "to", "on", "for", "inside", "outside", "between", "under", "above") and units[0][1] == "noun"
                phrase = "the " * article + _phrase(units)
                text = f"{text[:-2]} ({phrase})" if before == "-" else f"{text} {phrase}"
            text = f"{text} {joint}".strip()
            before = joint
        # The ground is no land here, and a person is responsible for something.
        text = text.replace("above the land", "above ground").replace("under the land", "below ground").replace(
            "responsible person about", "person responsible for")
        if self.asks == "done":
            text = f"whether the {text} was done"
        elif self.asks:
            text = f"whether there {'are' if self.parts[0][0][0][1] == 'plural' else 'is'} {('an ' if text[0] in 'aeio' else 'a ') * (self.parts[0][0][0][1] == 'noun')}{text}"
        if self.other:
            return f"Other answer about the {text}{self.between}{self.tail}"
        # Number of Arab towns, but name in Arabic.
        if re.match("number of .*", text):
            text = re.sub(r"\bArabic\b", "Arab", text)
        return text[0].upper() + text[1:] + self.between + self.tail

    def words(self):
        """Return the words in English order, such as owner name, to screen the label for personal data."""
        return " ".join(self._groups())

    def subjects(self):
        """Return the words of each side of an and or an or, because the driver and the vehicle are two subjects."""
        groups = self._groups()
        if not groups:
            return []
        found = [""]
        for words, (_, joint) in zip(groups, self.parts):
            found[-1] = f"{found[-1]} {words}".strip()
            if joint in ("and", "or", "about", "-"):
                found.append("")
        if self.parts[0][0][0][0] in ("count", "total", "average", "percentage", "rate"):
            # A number of citizens and residents counts both, but the name of the manager is a subject of its own.
            return [words for words in found[1:] if " " in words]
        return found

    def _groups(self):
        return [" ".join(english for english, _ in reversed(units)) for units, _ in self.parts or ()]


_MEASURES = {
    "count": ("Edd AEdAd", "count number num no nbr population people persons qty quantity total", "[^s]s$"),
    "share": ("nsbh nsb", "percent percentage pct ratio rate share proportion density", "(?:ity|cy)$"),
    "size": ("msAHh msAHAt", "area areas acreage footprint footprints size surface space extent hectares", "ity$"),
}


def unsaid_measure(label, words):
    """Say whether an Arabic label begins with a count, a share or an area that these English words do not mention.

    Bedrooms is a count and salinity a measure, although neither says so.
    """
    tokens = [_bare(token) for token in _TOKEN.findall(_prepared(label or "")[0].translate(_TO_SIGNS))]
    tokens = tokens[1:] if tokens[:1] == ["AjmAly"] else tokens
    return any(tokens and tokens[0] in starts.split() and not words & frozenset(english.split()) and not any(map(re.compile(said).search, words))
               for starts, english, said in _MEASURES.values())
